"""Defect: opening a file the system refuses to read answers a raw 500.

``open_path`` (app/engine/document.py) reads the file with ``open(path, "rb")`` before
taking the document lock and without catching ``OSError``. When Windows refuses the
read, the request ends in an unhandled ``PermissionError``: HTTP 500, body
``Internal Server Error`` (not JSON, no ``error`` code the page translates; the page
says "Erreur inattendue"). The server races itself: an open of a file while a save of
that same file replaces it (``os.replace``) gets that refusal, and the same race makes
the save fail (``save_failed``). The race is rare (1 raw 500 in 1 800 mixed requests of
12 threads, probe of the round 3 security pass); a file held without sharing by
another program gives the same refusal every time, which is what this test uses.

Expected (recette 7, property 2 of the security pass): a file that cannot be read is
refused by an error that carries a code (status 4xx, JSON ``error``), the document
opened before stays open; concurrent open and save requests never end in a raw 500.
"""

from __future__ import annotations

import http.client
import json
import os

import pytest

from fixtures import e01_pdfs

pytestmark = pytest.mark.skipif(os.name != "nt", reason="Windows sharing modes")


def _call(server, method, path, body=None):
    c = http.client.HTTPConnection("127.0.0.1", server.port, timeout=60)
    headers = {"Host": f"127.0.0.1:{server.port}", "X-Editor-Token": server.token}
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    c.request(method, path, body=data, headers=headers)
    r = c.getresponse()
    status, raw = r.status, r.read()
    c.close()
    try:
        payload = json.loads(raw)
    except ValueError:
        payload = None
    return status, payload, raw


def _hold_without_sharing(path):
    """Open ``path`` the way a program that locks its files does (share mode 0)."""
    import ctypes
    from ctypes import wintypes

    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateFileW.restype = wintypes.HANDLE
    k32.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID,
                                wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    k32.CloseHandle.argtypes = [wintypes.HANDLE]
    handle = k32.CreateFileW(str(path), 0x80000000, 0, None, 3, 0x80, None)  # GENERIC_READ, OPEN_EXISTING
    assert handle not in (None, wintypes.HANDLE(-1).value), ctypes.get_last_error()
    return lambda: k32.CloseHandle(handle)


def test_open_of_a_file_windows_refuses_to_read_is_a_refusal_not_a_raw_500(server, tmp_path):
    before = tmp_path / "avant.pdf"
    before.write_bytes(e01_pdfs.simple_pdf("Avant"))
    held = tmp_path / "verrouille.pdf"
    held.write_bytes(e01_pdfs.simple_pdf("Verrouille"))

    status, info, _raw = _call(server, "POST", "/api/document/open-path", {"path": str(before)})
    assert status == 200 and info["name"] == "avant.pdf"

    release = _hold_without_sharing(held)
    try:
        # Precondition, read apart: the file exists and nobody else can read it now.
        assert os.path.isfile(held)
        with pytest.raises(PermissionError):
            open(held, "rb").close()
        status, payload, raw = _call(server, "POST", "/api/document/open-path",
                                     {"path": str(held), "discard": True})
    finally:
        release()

    assert status != 500 and 400 <= status < 500, (status, raw[:200])
    assert isinstance(payload, dict) and payload.get("error"), raw[:200]
    status, info, _raw = _call(server, "GET", "/api/document")
    assert info["open"] and info["name"] == "avant.pdf"


"""Step 65, B16 (48/B19, point 19 of the recipe): a ``.lock`` file read only, replaced by a folder or
held by another program refuses only the writes.

app/routes/mentions.py ``held()`` opened ``<name>.lock`` with ``O_RDWR | O_CREAT`` even for a
read: with ``mentions.json.lock``, ``style_texte.json.lock`` and ``signature_gardee.json.lock``
damaged, every route answered 422 « cannot open the lock of … », the reads too, so the mentions,
the style and the signature kept stayed invisible. Expected (rule of step 65: a read neither
creates nor takes a lock for writing; a damaged lock blocks only the writes, with a true message):
the three reads give what is kept, a write is refused with its code of a failed write, never 500.
"""

from __future__ import annotations

import base64
import ctypes
import os
import shutil
import stat

import httpx
import pymupdf
import pytest

from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401 - autouse: never the real folder of the preferences

LOCKS = ("mentions.json.lock", "style_texte.json.lock", "signature_gardee.json.lock")


@pytest.fixture
def folder(tmp_path, monkeypatch):
    target = tmp_path / "prefs" / "preferences.json"
    monkeypatch.setenv("EDITEUR_PDF_PREFERENCES", str(target))
    return target.parent


def _png() -> bytes:
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 60, 20), True)
    pix.set_rect(pix.irect, (255, 255, 255, 0))
    pix.set_rect(pymupdf.IRect(5, 8, 55, 12), (20, 20, 20, 255))
    return pix.tobytes("png")


def _held_without_share(path):
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateFileW.restype = ctypes.c_void_p
    handle = kernel32.CreateFileW(str(path), 0xC0000000, 0, None, 3, 0x80, None)  # no share, open existing
    assert handle not in (None, ctypes.c_void_p(-1).value), ctypes.get_last_error()
    return lambda: kernel32.CloseHandle(ctypes.c_void_p(handle))


def _damage(folder, how):
    """Each lock damaged as ``how`` says; the function that puts it back."""
    undo = []
    for name in LOCKS:
        lock = folder / name
        if how == "read only":
            os.chmod(lock, stat.S_IREAD)
            undo.append(lambda lock=lock: os.chmod(lock, stat.S_IREAD | stat.S_IWRITE))
        elif how == "folder":
            lock.unlink()
            lock.mkdir()
            undo.append(lambda lock=lock: (shutil.rmtree(lock), lock.touch()))
        else:
            undo.append(_held_without_share(lock))
    return lambda: [u() for u in undo]


@pytest.mark.skipif(os.name != "nt", reason="the locks of Windows")
@pytest.mark.parametrize("how", ["read only", "folder", "held"])
def test_a_damaged_lock_refuses_the_writes_only(make_server, folder, how):
    server = make_server()

    def call(method, route, body=None):
        return httpx.request(method, server.url + route, json=body, headers=server.headers(), timeout=30)

    assert call("POST", "/api/mentions", {"text": "Lu et approuvé"}).status_code == 200
    assert call("PUT", "/api/mentions/style", {"font": "tiro", "size": 20, "color": "#1e40af"}).status_code == 200
    kept = call("POST", "/api/signature-gardee", {"kind": "draw", "width": 90, "height": 30, "png":
                "data:image/png;base64," + base64.b64encode(_png()).decode("ascii")})
    assert kept.status_code == 200, kept.text
    assert all((folder / name).is_file() for name in LOCKS)  # the decor: every lock made by a write

    undo = _damage(folder, how)
    try:
        reads = {
            "mentions": call("GET", "/api/mentions"),
            "style": call("GET", "/api/mentions/style"),
            "signature": call("GET", "/api/signature-gardee"),
        }
        seen = {name: r.status_code for name, r in reads.items()}
        assert seen == {"mentions": 200, "style": 200, "signature": 200}, {n: r.text[:200] for n, r in reads.items()}
        assert [m["text"] for m in reads["mentions"].json()["mentions"]] == ["Lu et approuvé"]
        assert reads["style"].json()["style"] == {"font": "tiro", "size": 20.0, "color": "#1e40af"}
        assert reads["signature"].json()["signature"]["kind"] == "draw"
        writes = {
            "mention": call("POST", "/api/mentions", {"text": "Bon pour accord"}),
            "style": call("PUT", "/api/mentions/style", {"font": "cour", "size": 12, "color": "#000000"}),
            "signature": call("POST", "/api/signature-gardee/taille", {"width": 50, "height": 20}),
        }
        codes = {name: (r.status_code, r.json().get("error")) for name, r in writes.items()}
        assert codes == {"mention": (422, "mentions_write_failed"), "style": (422, "mentions_write_failed"),
                         "signature": (422, "signature_gardee_write_failed")}, codes
    finally:
        undo()

"""Paths to the network, after the decision of the human of 2026-11-21 (a PDF on a NAS opens where it is).

Before that decision, every UNC path was refused before any network access (convention 3 of
CLAUDE.md, recipe 19), and this file proved it by the time of the answer and by the TCP table.
Since 2376c83, ``checked_path`` (app/engine/overlay.py) accepts a UNC path (``\\\\host\\share\\...``,
``//host/...``, ``\\\\?\\UNC\\host\\...``) as the Explorer does: Windows resolves the host and opens an
SMB connection, as the human asked. These tests were left asserting the old refusal (they failed
from 1.13 on); adapted on 2026-11-24 to what still has to hold:

* a share that does not answer gives a coded error in a bounded time, document unchanged;
* while Windows waits for that share (11 s for 192.0.2.1, where nobody answers), the rest of the
  editor answers at once: the network access never holds the document lock (the window froze on
  2026-11-24 when a computation held it);
* the device namespace (``\\\\.\\``, ``\\??\\``, other ``\\\\?\\`` forms) is still refused before any access.
"""

from __future__ import annotations

import threading
import time
import uuid

import httpx
import pytest

from fixtures import e03_pdfs

QUICK = 0.5    # seconds: a refusal before any access answers in milliseconds
BOUND = 45     # seconds: Windows gives up an SMB connection nobody answers in about 21 s
ABSENT = "192.0.2.1"  # TEST-NET-1: nobody answers, so the attempt lasts


def _absent_address() -> str:
    """An address of TEST-NET-1 not tried lately: Windows answers a share it just failed to
    reach from a cache, at once, and the wait under test would then not happen."""
    return f"192.0.2.{uuid.uuid4().int % 250 + 2}"


def _open(client):
    r = client.post("/api/document/open-file",
                    files={"file": ("p.pdf", e03_pdfs.pages_pdf(embed_font=False), "application/pdf")})
    assert r.status_code == 200
    return r.json()["revision"]


def _post(client, route, path):
    start = time.perf_counter()
    r = client.post(route, json={"path": path})
    return r, time.perf_counter() - start


def test_unc_image_path_to_an_absent_host_answers_a_coded_error(server):
    host = "hote-e03-" + uuid.uuid4().hex[:8]
    with httpx.Client(base_url=server.url, headers=server.headers(), timeout=BOUND + 15) as client:
        revision = _open(client)
        for path in (rf"\\{host}a\partage\image.png", f"//{host}b/partage/image.png",
                     rf"\\?\UNC\{host}c\partage\image.png"):
            r, took = _post(client, "/api/overlay/image-path", path)
            assert 400 <= r.status_code < 500 and r.json()["error"] == "file_not_found", (path, r.text)
            assert took < BOUND, (path, round(took, 2))
        info = client.get("/api/document").json()
    assert info["revision"] == revision and info["can_undo"] is False


@pytest.mark.parametrize("route", ["/api/overlay/image-path", "/api/document/open-path"])
def test_an_unreachable_share_does_not_hold_the_editor(server, route):
    path = rf"\\{_absent_address()}\partage\fichier-{uuid.uuid4().hex[:6]}" + (".png" if "image" in route else ".pdf")
    result = {}
    with httpx.Client(base_url=server.url, headers=server.headers(), timeout=BOUND + 15) as client:
        revision = _open(client)

        def call():
            with httpx.Client(base_url=server.url, headers=server.headers(), timeout=BOUND + 15) as other:
                result["r"], result["took"] = _post(other, route, path)

        worker = threading.Thread(target=call)
        worker.start()
        time.sleep(1.5)  # Windows is now trying the share
        # Precondition, read apart: the access to the share is still running.
        if not worker.is_alive():
            pytest.skip(f"the share answered in {result.get('took', 0):.2f}s: nothing to wait for")
        waits = []
        for probe in ("/api/document", "/api/document/page/0.png"):
            start = time.perf_counter()
            r = client.get(probe)
            waits.append((probe, r.status_code, round(time.perf_counter() - start, 2)))
        still_running = worker.is_alive()
        worker.join(BOUND + 15)
        info = client.get("/api/document").json()
    assert still_running, "the probes were not made while the share was being tried"
    assert all(status == 200 and took < 1 for _, status, took in waits), waits
    r = result["r"]
    assert 400 <= r.status_code < 500 and r.json()["error"] == "file_not_found", r.text
    assert result["took"] < BOUND, result["took"]
    assert info["revision"] == revision and info["can_undo"] is False


def test_device_namespace_is_still_refused_before_any_access(server):
    with httpx.Client(base_url=server.url, headers=server.headers(), timeout=30) as client:
        revision = _open(client)
        for path in (r"\\.\pipe\editeur-e03", r"\\.\C:\image.png", r"\??\C:\image.png",
                     r"\\?\GLOBALROOT\Device\image.png", rf"\\.\{ABSENT}\partage\image.png"):
            for route in ("/api/overlay/image-path", "/api/document/open-path"):
                r, took = _post(client, route, path)
                assert 400 <= r.status_code < 500 and r.json()["error"], (route, path, r.text)
                assert r.json()["error"] != "file_not_found", (route, path, r.text)
                assert took < QUICK, (route, path, round(took, 2))
        info = client.get("/api/document").json()
    assert info["revision"] == revision and info["can_undo"] is False

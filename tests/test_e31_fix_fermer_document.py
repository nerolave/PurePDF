"""« Fermer le document » and a window that closes while a computation holds the document (2026-11-24).

The human opened a form whose listing took 36 s and could neither close the document (there
was no command for it) nor close the window: its closing read ``document.is_modified()``,
which waits for the document lock, and its end waited for that lock again. Here: the engine
and the route of « Fermer », and the two helpers that never wait long. Since step 31 the engine
runs in a child process: the closing of the window asks it by ``GET /api/document`` within
0.5 s (``modified_or_busy(port, token)``), and the child releases the document at its end
(``release_document``); tests/test_e31_moteur.py proves both on a real child.
"""
from __future__ import annotations

import threading
import time

import pymupdf
import pytest

from app.engine import document, vierge
from app.engine.document import DocumentError
from app.window import modified_or_busy, release_document


def _pdf(pages: int = 2) -> bytes:
    doc = pymupdf.open()
    for _ in range(pages):
        doc.new_page()
    return doc.tobytes()


def _modify() -> None:
    document.apply("rotate", lambda doc: doc[0].set_rotation(90), label="Rotation")


@pytest.fixture(autouse=True)
def _fresh():
    document.close()
    yield
    document.close()


def test_close_an_unmodified_document():
    document.open_bytes(_pdf(), name="a.pdf")
    info = vierge.close_document()
    assert info == {"open": False}
    assert document.info() == {"open": False}


def test_close_with_nothing_open_is_not_an_error():
    assert vierge.close_document() == {"open": False}


def test_close_refuses_unsaved_changes_without_agreement():
    document.open_bytes(_pdf(), name="a.pdf")
    _modify()
    with pytest.raises(DocumentError) as err:
        vierge.close_document()
    assert err.value.code == "unsaved_changes"
    assert document.info()["open"] is True


def test_close_drops_changes_agreed_for_this_state_only():
    document.open_bytes(_pdf(), name="a.pdf")
    _modify()
    agreed = document.info()["revision"]
    _modify()  # changed after the agreement: asked again
    with pytest.raises(DocumentError) as err:
        vierge.close_document(discard=True, revision=agreed)
    assert err.value.code == "unsaved_changes"
    now = document.info()["revision"]
    assert vierge.close_document(discard=True, revision=now) == {"open": False}


def test_route_close(make_server):
    import httpx

    server = make_server()
    document.open_bytes(_pdf(), name="a.pdf")
    _modify()
    with httpx.Client(base_url=server.url, headers=server.headers()) as c:
        r = c.post("/api/document/close", json={})
        assert r.status_code == 409 and r.json()["error"] == "unsaved_changes"
        r = c.post("/api/document/close", json={"discard": True, "revision": document.info()["revision"]})
        assert r.status_code == 200 and r.json() == {"open": False}


@pytest.fixture
def held():
    """The document lock held by another thread, as a long computation holds it."""
    taken, release = threading.Event(), threading.Event()

    def hold():
        with document._lock:
            taken.set()
            release.wait(30)

    t = threading.Thread(target=hold, daemon=True)
    t.start()
    taken.wait(5)
    yield
    release.set()
    t.join(5)


def test_closing_the_window_does_not_wait_for_a_busy_document(make_server, held):
    server = make_server()
    start = time.monotonic()
    # busy counts as modified: the page asks its question before the window closes
    assert modified_or_busy(server.port, server.token, wait=0.2) is True
    assert time.monotonic() - start < 2


def test_end_of_the_window_gives_up_on_a_busy_document(held):
    start = time.monotonic()
    assert release_document(wait=0.2) is False
    assert time.monotonic() - start < 2


def test_window_helpers_read_a_free_document(make_server):
    server = make_server()
    document.open_bytes(_pdf(), name="a.pdf")
    assert modified_or_busy(server.port, server.token) is False
    _modify()
    assert modified_or_busy(server.port, server.token) is True
    assert release_document() is True
    assert document.info() == {"open": False}

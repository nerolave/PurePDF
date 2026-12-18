"""Review of the engine, finding 12: page operations take an optional revision, checked and
validated under the hold of the lock that applies.

Defect: ``rotate``, ``delete``, ``move`` and ``insert`` read the page count under one hold of the
lock, validated, then took the lock again to apply; no revision could be given. A request built
on an older view of the document acted on the pages that now carry those numbers.

Expected: a revision given that is not the current one is refused (409 ``stale_revision``, the
code of ``document`` and ``selection``), the document unchanged; a request without revision
behaves as before; the validation and the application share one hold of the lock.
"""

from __future__ import annotations

import threading

import httpx
import pytest

from app.engine import document, pages
from app.engine.document import DocumentError
from fixtures import e02_pdfs as f

W = f.WORDS
SOURCE = [(f.source_pdf(), "source.pdf")]


def _open():
    return document.open_bytes(f.words_pdf(), name="doc.pdf")


def _state():
    with document.locked() as doc:
        return f.page_words(doc), [p.rotation for p in doc]


@pytest.fixture
def api(make_server):
    server = make_server()

    def call(path, **kwargs):
        return httpx.post(server.url + path, headers=server.headers(), timeout=60, **kwargs)

    return call


OPERATIONS = {
    "rotate": lambda rev: pages.rotate([2], 90, revision=rev),
    "delete": lambda rev: pages.delete([2], revision=rev),
    "move": lambda rev: pages.move([2], 0, revision=rev),
    "insert": lambda rev: pages.insert(SOURCE, None, 2, revision=rev),
}


@pytest.mark.parametrize("name", list(OPERATIONS))
def test_an_older_revision_is_refused_and_changes_nothing(name):
    old = _open()["revision"]
    pages.delete([0])  # another operation since the view was read
    before = _state()
    history = document.info()["revision"]
    with pytest.raises(DocumentError) as err:
        OPERATIONS[name](old)
    assert err.value.code == "stale_revision" and err.value.status == 409
    assert _state() == before and document.info()["revision"] == history


@pytest.mark.parametrize("name", list(OPERATIONS))
def test_the_current_revision_is_accepted(name):
    _open()
    pages.delete([0])
    info = OPERATIONS[name](document.info()["revision"])
    assert info["can_undo"] and _state() != (W[1:], [0] * 4)


@pytest.mark.parametrize("bad", [True, "3", 1.0, [1]])
def test_a_revision_that_is_not_an_integer_is_refused(bad):
    _open()
    for name, run in OPERATIONS.items():
        with pytest.raises(DocumentError) as err:
            run(bad)
        assert err.value.code == "bad_request", name
    assert _state() == (W, [0] * 5)


def test_without_revision_nothing_changes():
    _open()
    pages.delete([0])
    pages.rotate([0], 90)
    pages.delete([3])
    pages.move([2], 0)
    pages.insert(SOURCE, None, 0)
    assert _state() == (["dune", "xenon", "yucca", "bleu", "cuivre"], [0, 0, 0, 90, 0])


def test_routes_refuse_an_older_revision_and_accept_none(api, tmp_path):
    old = _open()["revision"]
    assert api("/api/pages/rotate", json={"pages": [0], "delta": 90, "revision": old}).status_code == 200
    for path, body in [("/api/pages/rotate", {"pages": [0], "delta": 90}),
                       ("/api/pages/rotate", {"all": True, "delta": 90}),
                       ("/api/pages/delete", {"pages": [0]}),
                       ("/api/pages/move", {"pages": [4], "before": 0})]:
        r = api(path, json={**body, "revision": old})
        assert r.status_code == 409 and r.json()["error"] == "stale_revision", (path, r.text)
    src = tmp_path / "s.pdf"
    src.write_bytes(f.source_pdf())
    r = api("/api/pages/insert", json={"paths": [str(src)], "after": 0, "revision": old})
    assert r.status_code == 409 and r.json()["error"] == "stale_revision", r.text
    files = [("files", ("s.pdf", f.source_pdf(), "application/pdf"))]
    r = api("/api/pages/insert", files=files, data={"options": '{"after": 0, "revision": %d}' % old})
    assert r.status_code == 409 and r.json()["error"] == "stale_revision", r.text
    r = api("/api/pages/delete", json={"pages": [0], "revision": "x"})
    assert r.status_code in (400, 422) and r.json()["error"] == "bad_request", r.text
    assert _state() == (W, [90, 0, 0, 0, 0])
    now = document.info()["revision"]
    r = api("/api/pages/insert", files=files, data={"options": '{"after": 0, "revision": %d}' % now})
    assert r.status_code == 200 and r.json()["added"] == 2
    assert api("/api/pages/delete", json={"pages": [0]}).status_code == 200  # no revision: as before
    assert _state()[0] == ["xenon", "yucca"] + W[1:]


def test_the_validation_and_the_application_share_one_hold(monkeypatch):
    """Another deletion asked while this one validates waits for it: both are done, one after
    the other. Before, it slipped in between the validation and the application, and the list
    of pages kept, built on five pages, silently put back nothing of what was asked."""
    _open()
    real = pages.check_pages
    other = []

    def check(selected, count):
        result = real(selected, count)
        if not other:
            thread = threading.Thread(
                target=lambda: document.apply("delete", lambda doc: doc.delete_page(0)))
            other.append(thread)
            thread.start()
            thread.join(1)  # goes through at once when the lock is free
        return result

    monkeypatch.setattr(pages, "check_pages", check)
    pages.delete([4])
    other[0].join(10)
    assert _state()[0] == ["bleu", "cuivre", "dune"]

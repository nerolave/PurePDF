"""Fix ocr-progression (2026-12-18): « Reconnaissance Textuelle du document (OCR) » says how far it is.

Asked by the human: the conversion of « Corriger » shows its share, the reading of the text showed
only « en cours » until its end. ``ocr.progress()`` now gives the pages read out of the pages to
read, without the document lock that ``recognise`` holds throughout, and ``/api/ocr/progress``
returns it.

No real OCR here: the words are made up, each page waits until the test lets it go.
"""

from __future__ import annotations

import threading

import pymupdf
import pytest

from app.engine import document, ocr
from fixtures import e41_pdfs as F

R = pymupdf.Rect
SMALL = (300, 424)
WORDS = [(R(20, 20, 60, 32), "Total")]


@pytest.fixture(autouse=True)
def _closed():
    yield
    document.close()


@pytest.fixture
def stepped(monkeypatch):
    """Each page read waits for ``go``; ``reached`` is set once a page waits."""
    gate = {"go": threading.Semaphore(0), "reached": threading.Semaphore(0)}

    def words(page, _tessdata):
        gate["reached"].release()
        assert gate["go"].acquire(timeout=10), "the test never let the page go"
        return list(WORDS)

    monkeypatch.setattr(ocr, "_tessdata", lambda: "fake")
    monkeypatch.setattr(ocr, "_ocr_words", words)
    return gate


def _wait(gate) -> None:
    assert gate["reached"].acquire(timeout=10), "no page was read"


def test_progress_counts_the_pages_read_then_ends(stepped):
    document.open_bytes(F.scan_pdf(3, size=SMALL), name="scan.pdf")
    assert ocr.progress()["running"] is False
    out = {}
    worker = threading.Thread(target=lambda: out.update(ocr.recognise()))
    worker.start()
    seen = []
    for _ in range(3):
        _wait(stepped)
        seen.append(ocr.progress())  # read while recognise holds the document lock
        stepped["go"].release()
    worker.join(10)
    assert not worker.is_alive()
    assert [(p["running"], p["done"], p["total"]) for p in seen] == [(True, 0, 3), (True, 1, 3), (True, 2, 3)]
    assert ocr.progress() == {"running": False, "done": 3, "total": 3}
    assert out["recognised"] == [0, 1, 2]


def test_progress_counts_only_the_pages_asked(stepped):
    document.open_bytes(F.scan_pdf(4, size=SMALL), name="scan.pdf")
    worker = threading.Thread(target=lambda: ocr.recognise([1, 3]))
    worker.start()
    _wait(stepped)
    assert ocr.progress() == {"running": True, "done": 0, "total": 2}
    stepped["go"].release()
    _wait(stepped)
    assert ocr.progress() == {"running": True, "done": 1, "total": 2}
    stepped["go"].release()
    worker.join(10)
    assert ocr.progress()["running"] is False


def test_progress_ends_when_the_reading_fails(monkeypatch):
    document.open_bytes(F.scan_pdf(2, size=SMALL), name="scan.pdf")
    monkeypatch.setattr(ocr, "_tessdata", lambda: "fake")

    def broken(page, _tessdata):
        raise ValueError("the OCR stopped")

    monkeypatch.setattr(ocr, "_ocr_words", broken)
    with pytest.raises(document.OperationFailed):
        ocr.recognise()
    assert ocr.progress()["running"] is False


def test_the_route_gives_the_progress(stepped):
    from app.routes import ocr as route

    document.open_bytes(F.scan_pdf(2, size=SMALL), name="scan.pdf")
    worker = threading.Thread(target=ocr.recognise)
    worker.start()
    _wait(stepped)
    assert route.progress() == {"running": True, "done": 0, "total": 2}
    stepped["go"].release()
    _wait(stepped)
    stepped["go"].release()
    worker.join(10)
    assert route.progress()["running"] is False

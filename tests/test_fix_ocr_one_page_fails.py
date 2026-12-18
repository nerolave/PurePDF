"""Fix of 2026-11-29 (review of the engine, finding 2): one page whose text layer does not read
back cancelled the recognition of the whole document.

``ocr.recognise`` wrote the layer of every page inside one ``document.apply``; ``_write_layer``
raises ``RuntimeError`` when a word does not read back on its place, after its stream is written.
That one exception restored the snapshot: no page kept its text, and the same page failed again
at the next try.

Expected: the failing page is left out and reported (``skipped``, reason "layer"), the others are
recognised in one undoable step, each page read by the OCR once, and the failing page holds
nothing of the layer that was tried on it.

No real OCR here: the words are made up. No word list was found that makes the real check raise
(it raised in use before B06), so the failure is the real layer written, then the ``RuntimeError``
of the check.
"""

from __future__ import annotations

import pymupdf
import pytest

from app.engine import document, ocr, textedit
from app.engine.document import DocumentError
from fixtures import e41_pdfs as F

R = pymupdf.Rect
SMALL = (300, 424)
WORDS = [(R(20, 20, 60, 32), "Total"), (R(150, 150, 200, 162), "facture")]


@pytest.fixture
def fake_ocr(monkeypatch):
    """Every page reads as ``WORDS``; the pages read are listed."""
    read = []

    def words(page, _tessdata):
        read.append(page.number)
        return list(WORDS)

    monkeypatch.setattr(ocr, "_tessdata", lambda: "fake")
    monkeypatch.setattr(ocr, "_ocr_words", words)
    return read


def _failing(monkeypatch, pages: set) -> None:
    """The layer of the pages of ``pages`` is written, then refused as the read-back check does."""
    real = ocr._write_layer

    def write(page, words, lenient=False):
        kept = real(page, words, lenient)
        if page.number in pages:
            raise RuntimeError("the word 'facture' is not written on its place")
        return kept

    monkeypatch.setattr(ocr, "_write_layer", write)


def _texts() -> list:
    with document.locked() as doc:
        return [sorted(w[4] for w in textedit._text(page, "words")) for page in doc]


def _page_objects(page_no: int) -> tuple:
    """What the page is made of: its dictionary and the objects its contents and resources name."""
    with document.locked() as doc:
        x = doc.page_xref(page_no)
        return (doc.xref_object(x, compressed=True), doc[page_no].get_contents(),
                [f[1:] for f in doc[page_no].get_fonts(full=True)])


def test_one_page_that_does_not_read_back_is_skipped_and_the_others_kept(fake_ocr, monkeypatch):
    document.open_bytes(F.scan_pdf(3, size=SMALL), name="scan.pdf")
    before = _page_objects(1)
    _failing(monkeypatch, {1})

    done = ocr.recognise()

    assert done["recognised"] == [0, 2]
    assert done["skipped"] == [{"page": 1, "reason": "layer"}]
    assert done["words"] == 4
    assert _texts() == [["Total", "facture"], [], ["Total", "facture"]]
    assert _page_objects(1) == before  # nothing of the layer tried is left on the page
    assert sorted(fake_ocr) == [0, 1, 2]  # the OCR, the slow part, ran once per page
    info = done["info"]
    assert info["can_undo"] and info["modified"]
    # one step: one undo takes the whole recognition back
    document.undo()
    assert _texts() == [[], [], []]
    assert not document.info()["can_undo"]


def test_a_document_whose_every_page_fails_is_left_as_it_was(fake_ocr, monkeypatch):
    document.open_bytes(F.scan_pdf(2, size=SMALL), name="scan.pdf")
    _failing(monkeypatch, {0, 1})

    done = ocr.recognise()

    assert done["recognised"] == [] and done["words"] == 0
    assert done["skipped"] == [{"page": 0, "reason": "layer"}, {"page": 1, "reason": "layer"}]
    assert _texts() == [[], []]
    assert not done["info"]["can_undo"] and not done["info"]["modified"]


def test_another_failure_still_cancels_the_operation(fake_ocr, monkeypatch):
    """Only the layer of a page is forgiven: a failure of the OCR itself stays a failed operation."""
    def broken(page, _tessdata):
        raise RuntimeError("tesseract failed")

    monkeypatch.setattr(ocr, "_ocr_words", broken)
    document.open_bytes(F.scan_pdf(2, size=SMALL), name="scan.pdf")
    with pytest.raises(DocumentError) as refused:
        ocr.recognise()
    assert refused.value.code == "operation_failed"
    assert _texts() == [[], []]

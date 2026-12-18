"""Step 43, point 6: a document that becomes the open document with the flag raised is settled, at
the opening as at a replacement. The replacement of today is the conversion of a scan
(``scanedit`` works on ``document.copy_of``, which raises the flag again, and comes back through
``document._reopen``): proved on a made scan that carries a form with the flag. Undo, redo and a
refused operation keep the document settled (their cost: ``test_e43_parcours.py``).

Also the rule of a settling that fails: the PDF still opens, as it is (flag raised), never refused.
"""

from __future__ import annotations

import logging

import pymupdf
import pytest

from app.engine import document, ocr, scanedit
from fixtures import e05_pdfs, e08_formulaires_pdfs, e35_pdfs, e43_pdfs


@pytest.fixture
def languages(monkeypatch):
    monkeypatch.setenv(ocr.ENV, str(e05_pdfs.tessdata_dir()))
    yield
    scanedit.cancel()
    scanedit.wait(120)


def _scan_with_a_form() -> bytes:
    doc = pymupdf.open("pdf", e35_pdfs.letter(150).data)
    w = pymupdf.Widget()
    w.field_type = pymupdf.PDF_WIDGET_TYPE_TEXT
    w.field_name = "date"
    w.rect = pymupdf.Rect(400, 40, 560, 60)
    w.field_value = "5/12"
    doc[0].add_widget(w)
    doc.xref_set_key(w.xref, "AP", "null")  # drawn only by a reader that redraws it
    data = doc.tobytes()
    doc.close()
    return e43_pdfs.flagged(data)


def _flags() -> tuple[bool | None, bool | None]:
    with document.locked() as doc:
        copy = document.copy_of(doc)
        try:
            return e43_pdfs.flag_of(doc), e43_pdfs.flag_of(copy)
        finally:
            copy.close()


def test_the_conversion_of_a_scan_leaves_the_document_settled(languages):
    document.open_bytes(_scan_with_a_form(), name="scan_formulaire.pdf")
    assert _flags() == (False, True)
    assert scanedit.scanned()["pages"] == [0]
    revision = document.info()["revision"]
    result = scanedit.convert(0, "page")
    assert result["state"] == "done", result
    assert document.info()["revision"] != revision and document.info()["can_undo"]
    with document.locked() as doc:
        assert [w.field_name for w in doc[0].widgets()] == ["date"]
    # the copy the conversion worked on carried the flag; the document it became is settled
    assert _flags() == (False, True)
    document.undo()
    assert _flags() == (False, True)
    document.redo()
    assert _flags() == (False, True)


def test_a_reopening_with_the_flag_settles():
    """The rule itself, on ``_reopen``: bytes with the flag that become the open document."""
    data = e43_pdfs.flagged(e08_formulaires_pdfs.kinds_pdf())
    document.open_bytes(data, name="tous.pdf")
    with document.locked():
        document._reopen(data)
    assert _flags() == (False, True)


def test_a_settling_that_fails_opens_the_file_as_it_is(monkeypatch, caplog):
    data = e43_pdfs.flagged(e08_formulaires_pdfs.kinds_pdf())
    with e43_pdfs.world(False):  # the world of reference, its images read in it
        document.open_bytes(data, name="tous.pdf")
        expected = e43_pdfs.images()
    document.close()
    real = document._freeze

    def half_then_fails(doc):
        real(doc)  # everything settled and the flag lowered, then a failure
        raise RuntimeError("settling failed on purpose")

    monkeypatch.setattr(document, "_freeze", half_then_fails)
    with caplog.at_level(logging.WARNING, logger="app.engine.document"):
        info = document.open_bytes(data, name="tous.pdf")
    assert info["open"] is True and info["modified"] is False
    with document.locked() as doc:
        assert e43_pdfs.flag_of(doc) is True  # read again as it is
        objects = doc.xref_length()
    with pymupdf.open(stream=data, filetype="pdf") as raw:
        assert objects == raw.xref_length()
    assert e43_pdfs.images() == expected
    assert "settling failed on purpose" in caplog.text

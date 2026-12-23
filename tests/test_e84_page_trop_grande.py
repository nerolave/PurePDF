"""Step 84, validation: a page MuPDF refuses to draw at 300 dpi made the whole reading fail, and the
form panel took the document read for another one (its token changed, its xrefs did not)."""

from __future__ import annotations

import pymupdf
import pytest

from app.engine import document, ocr, overlay
from fixtures import e05_pdfs
from test_e84_document_garde import _made_up, rich_pdf  # noqa: F401


def test_a_page_too_large_to_draw_is_skipped_and_the_others_kept():
    doc = pymupdf.open("pdf", e05_pdfs.gray_png_pdf())
    for _ in range(2):
        doc.insert_pdf(pymupdf.open("pdf", e05_pdfs.gray_png_pdf()))
    doc[1].set_mediabox(pymupdf.Rect(0, 0, 14400, 14400))
    with pytest.raises(Exception, match="large"):
        doc[1].get_pixmap(dpi=ocr.DPI)
    document.open_bytes(doc.tobytes(), name="plan.pdf")
    result = ocr.recognise()
    assert result["recognised"] == [0, 2]
    assert result["skipped"] == [{"page": 1, "reason": "layer"}]


def test_the_form_stays_the_same_after_a_reading_and_not_after_an_undo():
    document.open_bytes(rich_pdf(), name="riche.pdf")
    with document.locked() as doc:
        token, xrefs = overlay.doc_token(doc), [w.xref for w in doc[0].widgets()]
    ocr.recognise()
    with document.locked() as doc:
        assert overlay.doc_token(doc) == token
        assert [w.xref for w in doc[0].widgets()] == xrefs
    document.undo()
    with document.locked() as doc:
        assert overlay.doc_token(doc) != token

"""Defect (security pass of step 35): a scanned page that carries a comment or a filled form field
is no scanned page any more, so it can never be made editable.

``scanedit._letters`` counts the letters of ``page.get_texttrace()``, which also reads the
appearance of the annotations and form fields of the page. A scan without text layer that carries
a FreeText comment of eight letters (« Vu le 5/12 », in the top margin, far from the text) or a
filled text field (the task « Formulaire » adds them) has 8 or 4 « visible » letters against 0
invisible ones: ``is_scanned`` says no. The panel « Corriger » announces nothing, ``start`` refuses
with ``scanedit_no_scan``, and the text tools give their old refusal on the page.

Expected (recipe 35, vocabulary and point 1; module contract of ``app/engine/scanedit.py``: « the page
shows no text of its own », « letters of the page content »): the text of an annotation or of a
field is no text of the page (the text tools of steps 04 and 07 leave it out too); the page,
covered by its image and without text of its own, is found as a scanned page and converts.
"""

from __future__ import annotations

import pymupdf
import pytest

from app.engine import document, ocr, scanedit, textedit
from fixtures import e05_pdfs, e35_pdfs


@pytest.fixture(autouse=True)
def languages(monkeypatch):
    monkeypatch.setenv(ocr.ENV, str(e05_pdfs.tessdata_dir()))
    yield
    scanedit.cancel()
    scanedit.wait(120)
    document.close()


def comment(page):
    page.add_freetext_annot(pymupdf.Rect(400, 40, 560, 60), "Vu le 5/12", fontsize=10)


def field(page):
    w = pymupdf.Widget()
    w.field_type = pymupdf.PDF_WIDGET_TYPE_TEXT
    w.field_name = "date"
    w.rect = pymupdf.Rect(400, 40, 560, 60)
    w.field_value = "5/12"
    page.add_widget(w)


@pytest.mark.parametrize("add", [comment, field], ids=["commentaire", "champ"])
def test_scan_with_a_comment_or_a_field_is_still_a_scanned_page(add):
    plain = e35_pdfs.letter(150).data
    doc = pymupdf.open("pdf", plain)
    add(doc[0])
    data = doc.tobytes()

    # Preconditions, read apart: the same scan without the annotation is a scanned page, and
    # the page with it has no text of its own (the text tools read none) and one annotation or
    # field, in the top margin, away from the letter (which starts at y = 110).
    document.open_bytes(plain, name="lettre.pdf")
    assert scanedit.scanned()["pages"] == [0]
    document.close()
    document.open_bytes(data, name="lettre-annotee.pdf", discard=True)
    with document.locked() as d:
        page = d[0]
        assert textedit._text(page, "words") == []
        extra = list(page.annots()) + list(page.widgets())
        assert len(extra) == 1 and extra[0].rect.y1 <= 60

    assert scanedit.scanned()["pages"] == [0]

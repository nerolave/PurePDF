"""Step 05, B01, the exceptions and the other path of the fix.

"Corriger le texte" (step 04) sends a scan word to the correction of the scan
(test_e05_b01_corriger_le_texte_etape_04_sur.py). A word of a program on a page
that also holds a recognised scan, off its image, stays with step 04: replaced as
before, the image untouched. A Shift+click that would take several scan words in
"Corriger le texte" is refused, the document unchanged: the scan corrects one word
at a time.
"""

from __future__ import annotations

import pymupdf
import pytest
from playwright.sync_api import expect

from app.engine import document, ocr
from fixtures import e05_pdfs
from test_e05_corriger import displayed, click_at, open_pdf, scan_page, tess  # noqa: F401


@pytest.fixture(scope="module")
def mixed():
    """The mixed page: recognised scan on top, a line of a program under the image."""
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv(ocr.ENV, tess())
        document.close()
        document.open_bytes(e05_pdfs.mixed_page_pdf(), name="m.pdf")
        ocr.recognise()
        with document.locked() as doc:
            data = e05_pdfs.with_software_line(doc.tobytes(no_new_id=True))
        document.close()
    return data


def image_stream(doc: pymupdf.Document) -> bytes:
    return doc.xref_stream_raw(doc[0].get_images()[0][0])


def activate_textedit(page, *, ui):
    tool = ui.command(page, "Corriger le texte")
    tool.click()
    expect(tool).to_have_attribute("aria-pressed", "true")


def test_word_off_the_image_of_a_mixed_page_stays_with_step_04(scan_page, ui, mixed):
    page = scan_page
    before = pymupdf.open("pdf", mixed)
    assert "numéro" in before[0].get_text().split()  # the scan is recognised
    open_pdf(page, ui, "m.pdf", mixed)
    activate_textedit(page, ui=ui)
    r, width = displayed(mixed, "ajoutée")
    click_at(page, (r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2, width)
    field = page.locator("#textedit-input")
    expect(field).to_have_value("ajoutée")
    field.fill("écrite")
    field.press("Enter")
    expect(page.locator(".message.success").last).to_have_text("Texte remplacé.")
    expect(page.locator(".message", has_text="Mot d'un scan")).to_have_count(0)
    with document.locked() as doc:
        words = doc[0].get_text().split()
        assert "écrite" in words and "ajoutée" not in words, words
        assert "numéro" in words
        assert image_stream(doc) == image_stream(before)


def test_shift_click_over_two_scan_words_is_refused(scan_page, ui, mixed):
    page = scan_page
    open_pdf(page, ui, "m.pdf", mixed)
    with document.locked() as doc:
        baseline = doc.tobytes(no_new_id=True)
    activate_textedit(page, ui=ui)
    r1, width = displayed(mixed, "Facture")
    r2, _w = displayed(mixed, "numéro")
    click_at(page, (r1.x0 + r1.x1) / 2, (r1.y0 + r1.y1) / 2, width)
    field = page.locator("#textedit-input")
    expect(field).to_have_value("Facture")
    img = page.locator("#page-image")
    scale = img.bounding_box()["width"] / width
    img.click(position={"x": (r2.x0 + r2.x1) / 2 * scale, "y": (r2.y0 + r2.y1) / 2 * scale},
              modifiers=["Shift"])
    expect(page.locator(".message.error").last).to_contain_text("Corrigez un seul mot à la fois")
    expect(field).to_have_value("Facture")  # the selection did not grow
    with document.locked() as doc:
        assert doc.tobytes(no_new_id=True) == baseline
    # the one word still selected goes to the correction of the scan
    field.fill("ZZZZ")
    field.press("Enter")
    expect(page.locator(".message.success").last).to_have_text("Texte remplacé.")
    expect(page.locator(".message.info", has_text="Mot d'un scan")).to_have_count(1)
    with document.locked() as doc:
        words = doc[0].get_text().split()
        assert "ZZZZ" in words and "Facture" not in words and "numéro" in words, words

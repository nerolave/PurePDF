"""Step 05, defect found by the ergonomics pass: "Corriger le texte" (step 04) on a
recognised scan leaves the old word readable in the image.

After "Reconnaissance Textuelle du document (OCR)", every word of a scan is also a word of the invisible text
layer. The step 04 tool "Corriger le texte", next to "Corriger le scan" in the toolbar,
takes such a word like any text: a click on "numéro" fills its panel, "Remplacer" says
"Texte remplacé.", and the new text is written visibly over the image while the pixels
of "numéro" stay untouched under it. The page then shows both words on top of each
other, and the text of the document says the new word while the image still says the
old one: the old word stays readable in the image (recipe 9 to 11 hold only for the scan
tool, and nothing turns the user to it).

Expected: either the step 04 tool refuses a recognised scan word with a French message
that points to "Corriger le scan" (the document unchanged), or the correction erases the
old word from the image as "Corriger le scan" does: the image of the page, extracted
from the document and read alone by the OCR, no longer holds "numéro".
"""

from __future__ import annotations

import pymupdf
from playwright.sync_api import expect

from app.engine import document
from fixtures import e05_pdfs
from test_e05_corriger import displayed, click_at, open_pdf, recognised, scan_page, tess  # noqa: F401


def image_words(doc: pymupdf.Document, page_no: int = 0) -> list:
    """Words the OCR reads in the image of the page alone (recipe 11)."""
    page = doc[page_no]
    xref = page.get_images(full=True)[0][0]
    raw = doc.extract_image(xref)
    pix = pymupdf.Pixmap(raw["image"])
    one = pymupdf.open()
    shown = one.new_page(width=pix.width, height=pix.height)
    shown.insert_image(shown.rect, pixmap=pix)
    tp = shown.get_textpage_ocr(language="fra+eng", tessdata=tess(), dpi=72, full=True)
    return [w[4] for w in shown.get_text("words", textpage=tp)]


def test_step_04_tool_on_a_scan_word_leaves_the_old_word_in_the_image(scan_page, ui, recognised):
    page = scan_page
    data = recognised["gray_png"]
    # precondition, read on the decor: the recognised scan holds "numéro" in its layer
    # and in its image
    before = pymupdf.open("pdf", data)
    assert "numéro" in before[0].get_text().split()
    assert "numéro" in image_words(before)

    open_pdf(page, ui, "g.pdf", data)
    with document.locked() as doc:
        baseline = doc.tobytes()
    tool = ui.command(page, "Corriger le texte")
    tool.click()
    expect(tool).to_have_attribute("aria-pressed", "true")
    r, width = displayed(data, "numéro")
    said = page.locator(".message.error").count()
    click_at(page, (r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2, width)
    field = page.locator("#textedit-input")
    # the answer to the click, whatever the load of the PC: the field opens, or a refusal is said
    page.wait_for_function(
        "n => { const f = document.getElementById('textedit-input');"
        " return (f && f.getClientRects().length > 0) || document.querySelectorAll('.message.error').length > n; }",
        arg=said, timeout=30000)
    if field.is_visible():
        errors = page.locator(".message.error").count()
        field.fill("ZZZZ")
        field.press("Enter")
        # the answer: the panel closes on a replacement, or an error message comes
        page.wait_for_function(
            "n => document.getElementById('panel-textedit').hidden"
            " || document.querySelectorAll('.message.error').length > n", arg=errors, timeout=30000)

    with document.locked() as doc:
        changed = doc.tobytes() != baseline
        after = pymupdf.open("pdf", doc.tobytes())
    if not changed:
        # a refusal: it must say so in French and point to the scan tool
        expect(page.locator(".message.error").last).to_contain_text("Corriger le scan")
        return
    assert "numéro" not in image_words(after), (
        "the step 04 tool wrote over the scan, the old word stays readable in the image; "
        f"text layer now: {after[0].get_text().split()}")

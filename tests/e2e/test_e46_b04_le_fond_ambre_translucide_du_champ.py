"""Step 46, ergonomics: the amber wash of the field aimed at lets the value printed in the PDF show
through, under the value the human types.

Recette 46, point 2 and mock-up B: the field aimed at on the page has « un fond ambre clair qui laisse
lire la valeur ». The page image under the layer of formulaire.js draws the appearance of every field
(its value printed in the PDF). Before step 46 the control of the page had an opaque background
(--form-bg) that hid this appearance; the wash of `.e08f-layer .e46-on` is translucent
(color-mix(--accent 18%, transparent)), so once a value has been written, the old printed value shows
under the control: typing « Marie » over « Jean Dupont » reads as a jumble of both. Same on a read only
field, whose « Valeur fixe » is printed twice at two sizes.

Expected: behind the text of the active control, nothing of the printed appearance can be seen (the
text of the control is hidden for the measure only, by a style of the test).
"""

from __future__ import annotations

from playwright.sync_api import expect
import pymupdf

from fixtures import e08_formulaires_pdfs as f

HIDE_TEXT = """() => { const s = document.createElement('style'); s.id = 'e46-measure';
  s.textContent = '#form-layer input { color: transparent !important; caret-color: transparent !important; }';
  document.head.appendChild(s); }"""
SHOW_TEXT = "() => document.getElementById('e46-measure').remove()"


def _settle(page):
    page.evaluate("() => new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)))")


def _dark_pixels(png: bytes, inset: int = 4) -> int:
    pix = pymupdf.Pixmap(png)
    if pix.alpha:
        pix = pymupdf.Pixmap(pix, 0)
    pix = pymupdf.Pixmap(pymupdf.csGRAY, pix)
    w, h, s = pix.width, pix.height, pix.samples
    return sum(1 for y in range(inset, h - inset) for x in range(inset, w - inset) if s[y * w + x] < 110)


def test_the_value_printed_in_the_pdf_does_not_show_under_the_field_aimed_at(page, ui):
    page.set_viewport_size({"width": 1280, "height": 800})
    ui.open_bytes(page, "e46.pdf", f.readonly_pdf())
    ui.wait_open(page, "e46.pdf", 1)
    page.wait_for_function("document.querySelectorAll('#form-layer [data-key]').length > 0")
    ui.open_task(page, "Formulaire")
    libre = page.locator("#form-layer").get_by_label("libre", exact=True)
    libre.click()
    page.keyboard.type("Jean Dupont")
    page.keyboard.press("Enter")
    # precondition 1: the value is written in the document, and its page image is shown again
    page.wait_for_function("""async () => (await Editor.api('/api/overlay/fields')).fields
        .some((x) => x.name === 'libre' && x.value === 'Jean Dupont')""")
    expect(page.locator("#doc-modified")).to_be_visible()
    page.wait_for_function("document.getElementById('page-image').complete")
    page.wait_for_timeout(500)
    # precondition 2: the page image prints the value under the field (layer hidden for the read)
    page.evaluate("document.getElementById('form-layer').style.visibility = 'hidden'")
    box = libre.bounding_box()
    printed = _dark_pixels(page.screenshot(clip=box))
    page.evaluate("document.getElementById('form-layer').style.visibility = ''")
    assert printed > 20, printed

    # the human comes back to the field and types another value
    libre.click()
    page.keyboard.press("Control+A")
    page.keyboard.type("Marie")
    _settle(page)
    assert libre.input_value() == "Marie"
    assert page.evaluate("document.activeElement.getAttribute('aria-label')") == "libre"
    page.evaluate(HIDE_TEXT)
    _settle(page)
    behind = _dark_pixels(libre.screenshot())
    page.evaluate(SHOW_TEXT)
    assert behind <= 5, (
        f"{behind} dark pixels of the printed value « Jean Dupont » show under « Marie » in the field aimed at")

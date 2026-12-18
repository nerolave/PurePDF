"""Step 72, defect: a form field committed by its loss of focus right after a pinch lost its text.

Review of round 2: the guard of the finger bridge (main.js) refused every call changing the document
until 400 ms after the last finger of a pinch. A text typed in a field of the form (formulaire.js),
then committed by leaving the field in that time, was refused: the layer loaded the document again
and the text typed went back to the old value, with no message.

Expected (recipe .claude/conv/editeur-pdf/recettes/72.md, point 3: the pinch only zooms): the text
typed is written in the document and stays in the field. The fingers are Chromium's, as in
``test_e72_pincer``; the field is left by Tab, the keyboard, which no press precedes.
"""

from __future__ import annotations

from playwright.sync_api import expect

from fixtures import e08_formulaires_pdfs as f
from test_e71_glisser_au_doigt import finger_page  # noqa: F401
from test_e72_pincer import pinch, touches, viewer_centre, zoom


def test_a_field_left_right_after_a_pinch_keeps_the_text_typed(finger_page, ui):
    page = finger_page
    ui.open_bytes(page, "formulaire.pdf", f.readonly_pdf())
    ui.wait_open(page, "formulaire.pdf", 1)
    page.wait_for_function("document.querySelectorAll('#form-layer .e08f-field').length > 0")
    libre = page.locator("#form-layer").get_by_label("libre")
    libre.click()
    page.keyboard.type("Bonjour")
    zoom0 = zoom(page)
    c = viewer_centre(page)
    pinch(page, (c[0], c[1] + 150), 100, 200, lift=False)
    touches(page, "touchEnd", [])
    page.keyboard.press("Tab")   # leaves the field within the 400 ms the guard of round 2 held
    assert zoom(page) > zoom0 * 1.3, (zoom0, zoom(page))
    page.wait_for_timeout(1000)  # the write, then the layer loaded again
    fields = f.wait_fields(page, "(fs) => fs.find((x) => x.name === 'libre').value !== ''", timeout=5.0)
    assert next(x for x in fields if x["name"] == "libre")["value"] == "Bonjour"
    expect(page.locator("#form-layer").get_by_label("libre")).to_have_value("Bonjour")

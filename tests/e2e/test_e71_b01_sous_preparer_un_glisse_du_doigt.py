"""Step 71, defect: a finger slide in « Préparer » leaves the lasso hooked to the mouse.

Recipe: .claude/conv/editeur-pdf/recettes/71.md, points 6, 7 and 8. Under « Préparer », no type of
field pressed, a finger slides on a blank place of the page: the page scrolls. Since the step,
main.js tells the press to the page as a mousedown; formprep.js starts its lasso on it without
cancelling it, so the touch stays the browser's, which scrolls and never sends the mouseup. The
lasso stays open: a move of the mouse without any button then draws its dashed frame from the
place of the finger, and the next click chooses the fields that frame covers.

Expected: once the finger is lifted, nothing of the slide is left; a move of the mouse without
button draws no frame, and a click on a blank place of the page chooses no field.
"""

from __future__ import annotations

import pymupdf
from playwright.sync_api import expect

from test_e71_glisser_au_doigt import finger_page, open_doc, slide  # noqa: F401

SHOTS = "tmp/boucle/editeur-pdf-71/t1-ergonomie/"


def _form_pdf() -> bytes:
    doc = pymupdf.open()
    for i in range(4):
        doc.new_page().insert_text((72, 100), f"Feuille {i + 1}", fontsize=20)
    w = pymupdf.Widget()
    w.field_type = pymupdf.PDF_WIDGET_TYPE_TEXT
    w.field_name = "nom"
    w.rect = pymupdf.Rect(300, 300, 460, 330)
    doc[0].add_widget(w)
    return doc.tobytes()


def test_a_finger_slide_in_preparer_leaves_no_lasso_to_the_mouse(finger_page, ui):
    page = finger_page
    open_doc(page, ui, _form_pdf(), "form.pdf", 4)
    ui.open_task(page, "Formulaire")
    page.locator('[role=group][aria-label="Partie du formulaire"]').get_by_role("button", name="Préparer", exact=True).click()
    field = page.locator("#formprep-layer .e29-field")
    # precondition, read apart: one field shown, none chosen, no type of field pressed
    expect(field).to_have_count(1)
    assert page.locator("#formprep-layer .e29-sel").count() == 0
    assert page.locator("#formprep-layer.e29-armed").count() == 0

    img = page.locator("#page-image").bounding_box()
    a = (img["x"] + 80, img["y"] + img["height"] * 0.7)   # blank, left of the field
    slide(page, a, (a[0], a[1] - 150))
    page.wait_for_timeout(400)

    # the mouse moves past the field, no button down
    box = field.bounding_box()
    page.mouse.move(box["x"] + box["width"] + 40, box["y"] - 40, steps=8)
    page.wait_for_timeout(200)
    lasso = page.locator(".e30-lasso").count()
    if lasso:
        page.locator("#viewer").screenshot(path=SHOTS + "lasso_accroche.png")
    assert lasso == 0, "a mouse move without button draws the lasso left by the finger slide"

    # a click on a blank place of the page chooses no field
    page.mouse.click(box["x"] + box["width"] + 40, box["y"] - 40)
    page.wait_for_timeout(300)
    assert page.locator("#formprep-layer .e29-sel").count() == 0, "the click chose the field under the lasso of the finger"

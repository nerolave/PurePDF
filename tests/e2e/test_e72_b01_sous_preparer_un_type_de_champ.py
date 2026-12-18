"""Step 72, defect: under « Préparer », a type of field pressed, a pinch creates a field.

Recipe: .claude/conv/editeur-pdf/recettes/72.md, point 3: « aucun cadre, texte ou zone n'est créé
par le pincement », and the gesture of the first finger « s'arrête sans rien poser ». In the task
« Formulaire », part « Préparer », the type « Texte » pressed in « Types de champ », two fingers
put on the page and parted zoom it, as they should; but the press of the first finger starts the
rectangle of a new field (formprep.js, mousedown of the page) and the mouseup the finger bridge
sends when the second finger lands (main.js, giveUp, marked noTap) ends it: a field « Texte1 » of
the default size is created where the first finger was, and the type is released. The same with
the first finger put first and slid a little, then the second.

Expected: after the pinch, no field is created (the history holds nothing), whether the two
fingers land together or one after the other. The fingers are Chromium's, as in ``test_e72_pincer``.
"""

from __future__ import annotations

import pymupdf
from playwright.sync_api import expect

from test_e71_glisser_au_doigt import finger_page, open_doc  # noqa: F401
from test_e72_pincer import pinch, touches, viewer_centre, zoom

SHOTS = "tmp/boucle/editeur-pdf-72/t1-ergonomie/"


def _pdf() -> bytes:
    doc = pymupdf.open()
    for i in range(3):
        doc.new_page().insert_text((72, 100), f"Feuille {i + 1}", fontsize=20)
    return doc.tobytes()


def _prepare_with_texte_pressed(page, ui) -> None:
    open_doc(page, ui, _pdf(), "form.pdf", 3)
    ui.open_task(page, "Formulaire")
    page.locator('[role=group][aria-label="Partie du formulaire"]').get_by_role(
        "button", name="Préparer", exact=True).click()
    kind = page.get_by_role("toolbar", name="Types de champ").get_by_role("button", name="Texte")
    kind.click()
    # precondition, read apart: the type pressed, no field on the page, nothing to undo
    expect(kind).to_have_attribute("aria-pressed", "true")
    expect(page.locator("#formprep-layer.e29-armed")).to_have_count(1)
    assert page.locator("#formprep-layer .e29-field").count() == 0
    assert page.evaluate("Editor.state.doc.undo_label") in (None, "")


def test_two_fingers_together_under_preparer_create_no_field(finger_page, ui):
    page = finger_page
    _prepare_with_texte_pressed(page, ui)
    pinch(page, viewer_centre(page), 100, 220)
    assert zoom(page) > 2, zoom(page)
    page.wait_for_timeout(800)
    created = page.locator("#formprep-layer .e29-field").count()
    if created:
        page.locator("#viewer").screenshot(path=SHOTS + "preparer_champ_du_pincement.png")
    assert created == 0, f"the pinch created {created} field(s): {page.evaluate('Editor.state.doc.undo_label')}"
    assert page.evaluate("Editor.state.doc.undo_label") in (None, "")


def test_a_second_finger_under_preparer_creates_no_field(finger_page, ui):
    page = finger_page
    _prepare_with_texte_pressed(page, ui)
    c = viewer_centre(page)
    a = (c[0] - 100, c[1])
    touches(page, "touchStart", [a])
    for k in range(1, 6):
        touches(page, "touchMove", [(a[0] + 10 * k, a[1] + 6 * k)])
        page.wait_for_timeout(16)
    b = (a[0] + 50, a[1] + 30)
    touches(page, "touchStart", [b, (b[0] + 100, b[1])])
    for k in range(1, 8):
        touches(page, "touchMove", [(b[0] - 5 * k, b[1]), (b[0] + 100 + 5 * k, b[1])])
        page.wait_for_timeout(20)
    touches(page, "touchEnd", [])
    page.wait_for_timeout(800)
    assert zoom(page) > 1.5, zoom(page)
    created = page.locator("#formprep-layer .e29-field").count()
    assert created == 0, f"the pinch created {created} field(s): {page.evaluate('Editor.state.doc.undo_label')}"
    assert page.evaluate("Editor.state.doc.undo_label") in (None, "")

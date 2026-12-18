"""Step 72, B01 as a category: a pinch never ends the gesture of the first finger with an effect.

Recipe: .claude/conv/editeur-pdf/recettes/72.md, point 3: when a second finger lands, the gesture of
one finger in progress « s'arrête sans rien poser, déplacer ni sélectionner de plus ». The rule lives
in the finger bridge of main.js for every module; B01 (a field laid under « Préparer », test
``test_e72_b01_sous_preparer_un_type_de_champ``) was one case of it. Here two more: a field of the
form dragged by the first finger under « Préparer », and the format painter loaded, the first finger
on a word of a case of « Texte ». The fingers are Chromium's, as in ``test_e72_pincer``.
"""

from __future__ import annotations

import pymupdf
from playwright.sync_api import expect

from test_e27_pinceau_texte import AREA, arm, bar, brush, click_char, lay, spans, _CHAR
from test_e71_glisser_au_doigt import finger_page, open_doc  # noqa: F401
from test_e72_pincer import touches, zoom


def _pdf() -> bytes:
    doc = pymupdf.open()
    for i in range(3):
        doc.new_page().insert_text((72, 100), f"Feuille {i + 1}", fontsize=20)
    return doc.tobytes()


def _pinch_after(page, a) -> None:
    """The first finger put at ``a`` and slid a little, then a second finger: a pinch that parts."""
    touches(page, "touchStart", [a])
    for k in range(1, 6):
        touches(page, "touchMove", [(a[0] + 8 * k, a[1] + 5 * k)])
        page.wait_for_timeout(16)
    b = (a[0] + 40, a[1] + 25)
    touches(page, "touchStart", [b, (b[0] + 100, b[1])])
    for k in range(1, 8):
        touches(page, "touchMove", [(b[0] - 5 * k, b[1]), (b[0] + 100 + 5 * k, b[1])])
        page.wait_for_timeout(20)
    touches(page, "touchEnd", [])
    page.wait_for_timeout(800)


def test_a_pinch_after_a_field_dragged_under_preparer_moves_it_not(finger_page, ui):
    page = finger_page
    open_doc(page, ui, _pdf(), "form.pdf", 3)
    ui.open_task(page, "Formulaire")
    page.locator('[role=group][aria-label="Partie du formulaire"]').get_by_role(
        "button", name="Préparer", exact=True).click()
    page.get_by_role("toolbar", name="Types de champ").get_by_role("button", name="Texte").click()
    img = page.locator("#page-image").bounding_box()
    page.mouse.click(img["x"] + img["width"] * 0.3, img["y"] + img["height"] * 0.3)
    field = page.locator("#formprep-layer .e29-field")
    expect(field).to_have_count(1)
    page.wait_for_function("Editor.state.doc.undo_label === 'Créer le champ Texte1'")
    rect = page.evaluate("Editor.api('/api/formprep/fields').then((d) => d.fields.map((f) => f.rect))")
    before = field.bounding_box()
    zoom0 = zoom(page)
    _pinch_after(page, (before["x"] + before["width"] / 2, before["y"] + before["height"] / 2))
    assert zoom(page) > zoom0 * 1.3, (zoom0, zoom(page))
    # the field is where it was in the document: the history holds the creation only
    assert page.evaluate("Editor.state.doc.undo_label") == "Créer le champ Texte1"
    after = page.evaluate("Editor.api('/api/formprep/fields').then((d) => d.fields.map((f) => f.rect))")
    assert after == rect, (rect, after)


def test_a_pinch_from_a_word_with_the_painter_loaded_paints_nothing(finger_page, ui):
    page = finger_page
    open_doc(page, ui)
    arm(page, ui)
    first = lay(page, 0.2, 0.2, "Alpha fort")
    for _ in range(4):
        page.keyboard.press("Shift+ArrowLeft")
    bar(page).get_by_role("button", name="Gras", exact=True).click()
    second = lay(page, 0.2, 0.5, "Beta mot final")
    click_char(page, first.get_by_role("textbox", name=AREA), "fort", 1)
    brush(page).click()
    expect(brush(page)).to_have_attribute("aria-pressed", "true")
    shown = spans(second)
    p = page.evaluate(_CHAR, [second.get_by_role("textbox", name=AREA).element_handle(), "mot", 1])
    _pinch_after(page, (p["x"], p["y"]))
    got = spans(second)
    assert got == shown, (shown, got)

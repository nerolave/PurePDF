"""Step 30, B14: one Ctrl+Z or one Ctrl+Y on a button of a panel of « Préparer » plays one step.

Recette 30, point 15, and the guide: « Chaque geste est une étape de l'historique : Ctrl+Z
l'annule, Ctrl+Y le rétablit ». The keydown handler of the panel (formprep.js, step 29) clicks
« Annuler » or « Rétablir »; the handler of the document (core.js) played the key a second time
when the focus was on a button. The category: every button of the panel, a command of a
selection (step 30) as a button of a choice of a list (step 29), for Ctrl+Z and for Ctrl+Y.
The test of the validator (test_e30_ctrl_z_sur_un_bouton_du_panneau.py) keeps the first case.
A precondition raises RuntimeError, never AssertionError.
"""

from __future__ import annotations

from playwright.sync_api import expect

from fixtures import e29_pdfs
from test_e30_ctrl_z_sur_un_bouton_du_panneau import MODE, _pdf, _rects, _until_changed

TYPES = '[role=toolbar][aria-label="Types de champ"]'
PROPS = "#panel-form .e29-props"


def _key_on_button(page, locator, key):
    """``key`` pressed with the focus on the button ``locator`` of the panel."""
    locator.focus()
    if not page.evaluate("document.activeElement.tagName === 'BUTTON'"
                         " && !!document.activeElement.closest('#panel-form .e29-props')"):
        raise RuntimeError("precondition: the focus is on a button of the panel")
    page.keyboard.press(key)


def _until(page, read, before, timeout=10.0):
    for _ in range(int(timeout * 10)):
        if read(page) != before:
            page.wait_for_timeout(500)
            return read(page)
        page.wait_for_timeout(100)
    raise RuntimeError(f"precondition: still {before} after {timeout} s")


def test_ctrl_y_on_a_command_of_the_selection_redoes_one_step(page, ui):
    ui.open_bytes(page, "trois.pdf", _pdf())
    ui.wait_open(page, "trois.pdf", 1)
    ui.open_task(page, "Formulaire")
    page.locator(MODE).get_by_role("button", name="Préparer", exact=True).click()
    page.locator('.e29-field[data-name="a"]').click()
    page.locator('.e29-field[data-name="b"]').click(modifiers=["Shift"])
    page.locator('.e29-field[data-name="c"]').click(modifiers=["Shift"])
    start = _rects(page)
    align = page.locator("#panel-form").get_by_role("button", name="Aligner à gauche")
    align.click()
    aligned = _until_changed(page, start)
    spread_button = page.locator("#panel-form").get_by_role("button", name="Répartir verticalement")
    spread_button.click()
    spread = _until_changed(page, aligned)
    _key_on_button(page, spread_button, "Control+z")
    assert _until_changed(page, spread) == aligned, "one Ctrl+Z on « Répartir » undid more than one step"
    _key_on_button(page, spread_button, "Control+z")
    if _until_changed(page, aligned) != start:
        raise RuntimeError("precondition: two Ctrl+Z bring the fields back to the start")
    _key_on_button(page, align, "Control+y")
    after = _until_changed(page, start)
    assert after == aligned, f"one Ctrl+Y gave {after}, expected the aligned fields {aligned} (spread {spread})"


def _labels(page):
    return [c["label"] for c in page.evaluate("Editor.api('/api/formprep/fields')")["fields"][0]["props"]["choices"]]


def test_ctrl_z_and_ctrl_y_on_a_button_of_a_choice_play_one_step(page, ui):
    ui.open_bytes(page, "liste.pdf", e29_pdfs.no_field_pdf())
    ui.wait_open(page, "liste.pdf", 1)
    ui.open_task(page, "Formulaire")
    page.locator(MODE).get_by_role("button", name="Préparer", exact=True).click()
    page.locator(TYPES).get_by_role("button", name="Liste déroulante", exact=True).click()
    image = page.locator("#page-image").bounding_box()
    page.mouse.click(round(image["x"] + 80), round(image["y"] + 80))
    _until(page, lambda p: len(p.evaluate("Editor.api('/api/formprep/fields')")["fields"]), 0)
    for n, label in enumerate("ABC", start=1):
        page.locator(PROPS).get_by_label("Nouveau choix", exact=True).click()
        page.keyboard.type(label)
        page.keyboard.press("Enter")
        expect(page.locator(PROPS).get_by_label(f"Choix {n}", exact=True)).to_have_value(label)
    _until(page, lambda p: len(_labels(p)) < 3, True)
    page.locator(PROPS).get_by_role("button", name="Descendre : A", exact=True).click()
    if _until(page, _labels, ["A", "B", "C"]) != ["B", "A", "C"]:
        raise RuntimeError(f"precondition: « Descendre : A » gives B, A, C, read {_labels(page)}")
    page.locator(PROPS).get_by_role("button", name="Descendre : A", exact=True).click()
    if _until(page, _labels, ["B", "A", "C"]) != ["B", "C", "A"]:
        raise RuntimeError(f"precondition: a second « Descendre : A » gives B, C, A, read {_labels(page)}")
    button = page.locator(PROPS).get_by_role("button", name="Monter : A", exact=True)
    _key_on_button(page, button, "Control+z")
    assert _until(page, _labels, ["B", "C", "A"]) == ["B", "A", "C"], "one Ctrl+Z on a choice undid more than one step"
    _key_on_button(page, page.locator(PROPS).get_by_role("button", name="Monter : A", exact=True), "Control+z")
    if _until(page, _labels, ["B", "A", "C"]) != ["A", "B", "C"]:
        raise RuntimeError(f"precondition: two Ctrl+Z give A, B, C, read {_labels(page)}")
    _key_on_button(page, page.locator(PROPS).get_by_role("button", name="Descendre : A", exact=True), "Control+y")
    after = _until(page, _labels, ["A", "B", "C"])
    assert after == ["B", "A", "C"], f"one Ctrl+Y on a choice gave {after}, expected B, A, C"

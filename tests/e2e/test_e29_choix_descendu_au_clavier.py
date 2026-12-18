"""Step 29, validator (ergonomics): a choice moved down by the keyboard keeps the focus on its own
button.

Defect: in « Préparer », the panel of a Liste déroulante with the choices A, B, C. The focus on
« Descendre : A », Entrée moves A below B; the panel is built again and the focus goes back to the
button at the same place, which is now « Descendre : B ». A second Entrée, meant to bring A to the
end, moves B down and gives back the order A, B, C: by the keyboard a choice never goes down two
places, and the gesture undoes itself without a word.

Expected (recette 29, point 17: monter, descendre les choix; task: « choix d'une liste
manipulables au clavier »): after « Descendre », the focus follows the choice moved, so that a
second Entrée moves it once more (order B, C, A).
"""

from __future__ import annotations

import pytest
from playwright.sync_api import expect

from fixtures import e29_pdfs

MODE = '[role=group][aria-label="Partie du formulaire"]'
TYPES = '[role=toolbar][aria-label="Types de champ"]'
PROPS = "#panel-form .e29-props"


def _labels(page):
    return [c["label"] for c in page.evaluate("Editor.api('/api/formprep/fields')")["fields"][0]["props"]["choices"]]


def test_a_choice_goes_down_twice_by_two_entree(page, ui):
    ui.open_bytes(page, "liste.pdf", e29_pdfs.no_field_pdf())
    ui.wait_open(page, "liste.pdf", 1)
    ui.open_task(page, "Formulaire")
    page.locator(MODE).get_by_role("button", name="Préparer", exact=True).click()
    page.locator(TYPES).get_by_role("button", name="Liste déroulante", exact=True).click()
    image = page.locator("#page-image").bounding_box()
    page.mouse.click(round(image["x"] + 80), round(image["y"] + 80))
    page.wait_for_function("Editor.api('/api/formprep/fields').then(d => d.fields.length === 1)")
    new = page.locator(PROPS).get_by_label("Nouveau choix", exact=True)
    for n, label in enumerate("ABC", start=1):
        new.click()
        page.keyboard.type(label)
        page.keyboard.press("Enter")
        page.wait_for_function("(n) => Editor.api('/api/formprep/fields').then(d => d.fields[0].props.choices.length === n)",
                               arg=n)
        expect(page.locator(PROPS).get_by_label(f"Choix {n}", exact=True)).to_have_value(label)
        new = page.locator(PROPS).get_by_label("Nouveau choix", exact=True)
    if _labels(page) != ["A", "B", "C"]:
        raise RuntimeError(f"precondition: choices A, B, C, read {_labels(page)}")

    page.locator(PROPS).get_by_role("button", name="Descendre : A", exact=True).focus()
    page.keyboard.press("Enter")
    page.wait_for_function("Editor.api('/api/formprep/fields').then(d => d.fields[0].props.choices[0].label === 'B')")
    page.wait_for_timeout(500)
    page.keyboard.press("Enter")
    page.wait_for_timeout(1500)
    assert _labels(page) == ["B", "C", "A"], (
        f"a second Entrée on « Descendre » did not move the same choice again: {_labels(page)}, focus on "
        + repr(page.evaluate("document.activeElement.getAttribute('aria-label')")))

"""Step 29, validator (ergonomics): renaming the default choice of a list keeps it the default.

Defect: in « Préparer », the combo box ``pays`` of a form of another software has the choices
France (FR), Belgique (BE), Suisse (CH) and the default choice France. Renaming the choice « France »
into « Francee » in the panel (field « Choix 1 », Entrée) writes the choices, and the default choice
is silently emptied (GET /api/formprep/fields: ``default`` becomes ""): the property « Choix par
défaut » is lost although the user did not touch it.

Expected (recette 29, points 12 and 17; a gesture changes only what it names): the default choice
stays on the choice that was renamed (its new export value), and the other properties stay.
"""

from __future__ import annotations

from playwright.sync_api import expect

from fixtures import e29_pdfs

MODE = '[role=group][aria-label="Partie du formulaire"]'
PROPS = "#panel-form .e29-props"


def _pays(page):
    return [f for f in page.evaluate("Editor.api('/api/formprep/fields')")["fields"] if f["name"] == "pays"][0]


def test_the_default_choice_renamed_stays_the_default(page, ui):
    ui.open_bytes(page, "formulaire.pdf", e29_pdfs.other_software_form())
    ui.wait_open(page, "formulaire.pdf", 3)
    ui.open_task(page, "Formulaire")
    page.locator(MODE).get_by_role("button", name="Préparer", exact=True).click()
    before = _pays(page)["props"]
    if before.get("default") != "FR" or before["choices"][0] != {"label": "France", "export": "FR"}:
        raise RuntimeError(f"precondition: default FR on the first choice France, read {before}")

    page.locator('#formprep-layer .e29-field[data-name="pays"]').click()
    first = page.locator(PROPS).get_by_label("Choix 1", exact=True)
    expect(first).to_have_value("France")
    first.click()
    first.press("End")
    page.keyboard.type("e")
    page.keyboard.press("Enter")
    page.wait_for_function("Editor.api('/api/formprep/fields').then(d => d.fields.some("
                           "f => f.name === 'pays' && f.props.choices[0].label === 'Francee'))")
    after = _pays(page)["props"]
    exports = [c["export"] for c in after["choices"]]
    assert after.get("default") and after["default"] == after["choices"][0]["export"], (
        f"the default choice was lost by renaming its choice: default {after.get('default')!r}, choices {exports}")

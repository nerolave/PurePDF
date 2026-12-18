"""Step 29, round 3, ergonomics: a choice renamed, then chosen at once in « Choix par défaut », is not the default.

Defect: in a Liste déroulante with the choices Alpha, Beta, Gamma, the user renames Gamma into Gama and
leaves the box by a click on « Choix par défaut ». While the write of the new name is still running,
the list « Choix par défaut » still offers « Gamma » (its options were built before the rename, the
panel is not rebuilt on a rename), and choosing that fourth option asks the default « Gamma », a choice
that no longer exists: the engine refuses it (« Cette valeur n'est pas acceptée : vérifiez-la, puis
validez de nouveau. », a choice the panel itself offered) and the field ends with no default at all
(GET /api/formprep/fields).

Expected (choice of round 3: every gesture on the choices, default included, starts from the choices
the user sees, writes still queued included): the fourth option is the choice renamed, and choosing it
makes « Gama » the default of the field.
"""

from __future__ import annotations

import pytest
from playwright.sync_api import expect

from fixtures import e29_pdfs

MODE = '[role=group][aria-label="Partie du formulaire"]'
TYPES = '[role=toolbar][aria-label="Types de champ"]'
PROPS = "#panel-form .e29-props"


def _props(page):
    fields = page.evaluate("Editor.api('/api/formprep/fields')")["fields"]
    return fields[0]["props"] if fields else None


def test_a_choice_renamed_then_chosen_as_default_by_the_list_is_the_default(page, ui):
    ui.open_bytes(page, "liste.pdf", e29_pdfs.no_field_pdf())
    ui.wait_open(page, "liste.pdf", 1)
    ui.open_task(page, "Formulaire")
    page.locator(MODE).get_by_role("button", name="Préparer", exact=True).click()
    page.locator(TYPES).get_by_role("button", name="Liste déroulante", exact=True).click()
    img = page.locator("#page-image").bounding_box()
    page.mouse.click(round(img["x"] + 120), round(img["y"] + 120))
    page.wait_for_function("Editor.api('/api/formprep/fields').then(d => d.fields.length === 1)")
    for n, label in enumerate(["Alpha", "Beta", "Gamma"], start=1):
        new = page.locator(PROPS).get_by_label("Nouveau choix", exact=True)
        new.fill(label)
        new.press("Enter")
        page.wait_for_function("(n) => Editor.api('/api/formprep/fields')"
                               ".then(d => d.fields[0].props.choices.length === n)", arg=n)
        expect(page.locator(PROPS).get_by_label(f"Choix {n}", exact=True)).to_have_value(label)
    before = _props(page)
    if [c["label"] for c in before["choices"]] != ["Alpha", "Beta", "Gamma"] or before.get("default"):
        raise RuntimeError(f"precondition: choices Alpha, Beta, Gamma without default, read {before}")

    # each write of a property answers 1 s late: the next gesture comes while it is still running
    page.evaluate("""() => {
      const real = window.fetch;
      window.fetch = async (path, init) => {
        const reply = await real(path, init);
        if (String(path).includes('/api/formprep/props')) await new Promise((r) => setTimeout(r, 1000));
        return reply;
      };
    }""")
    third = page.locator(PROPS).get_by_label("Choix 3", exact=True)
    third.click()
    third.press("Control+a")
    page.keyboard.type("Gama")
    default = page.locator(PROPS).get_by_label("Choix par défaut", exact=True)
    default.click()  # the box of the choice is left: its new name is asked
    page.keyboard.press("Escape")
    if page.locator(PROPS).get_by_label("Choix 3", exact=True).input_value() != "Gama":
        raise RuntimeError("precondition: the panel shows the choice renamed Gama")
    page.wait_for_timeout(150)
    shown = page.locator(PROPS).get_by_label("Choix par défaut", exact=True).evaluate(
        "(s) => [...s.options].map((o) => o.textContent)")
    print("options of « Choix par défaut » while the rename is written:", shown)
    # the fourth option, the choice the user just renamed
    page.locator(PROPS).get_by_label("Choix par défaut", exact=True).select_option(index=3)
    page.wait_for_timeout(3500)  # every write queued has ended
    after = _props(page)
    if [c["label"] for c in after["choices"]] != ["Alpha", "Beta", "Gama"]:
        raise RuntimeError(f"precondition: the rename is written, read {after['choices']}")
    assert after.get("default") == "Gama", (
        f"the choice renamed then chosen as default is not the default: {after.get('default')!r}, "
        f"options offered while the rename was written: {shown}")

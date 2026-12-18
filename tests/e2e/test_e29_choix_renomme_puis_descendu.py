"""Step 29, validator (ergonomics of closing): a choice renamed then moved at once keeps its new name.

Defect: in « Préparer », a Liste déroulante has the choices Alpha, Beta, Gamma. The user types
« Alfa » over « Choix 1 » and, without pressing Entrée, clicks the button « Descendre » of the same
row (the natural gesture: rename, then move). The rename is committed when the field loses the
focus, but the move is computed from the choices of the document before the rename was written:
the second write puts back « Alpha » (GET /api/formprep/fields reads Beta, Alpha, Gamma). The name
typed is lost without a word.

Expected (recette 29, point 17: renommer, monter, descendre les choix; a gesture never loses a
property typed): the choices read Beta, Alfa, Gamma.
"""

from __future__ import annotations

from playwright.sync_api import expect

from fixtures import e29_pdfs

MODE = '[role=group][aria-label="Partie du formulaire"]'
TYPES = '[role=toolbar][aria-label="Types de champ"]'
PROPS = "#panel-form .e29-props"


def _labels(page):
    fields = page.evaluate("Editor.api('/api/formprep/fields')")["fields"]
    return [c["label"] for c in fields[0]["props"]["choices"]] if fields else None


def test_a_choice_renamed_then_moved_down_keeps_its_new_name(page, ui):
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
    if _labels(page) != ["Alpha", "Beta", "Gamma"]:
        raise RuntimeError(f"precondition: the choices Alpha, Beta, Gamma, read {_labels(page)}")

    first = page.locator(PROPS).get_by_label("Choix 1", exact=True)
    first.click()
    first.press("Control+a")
    page.keyboard.type("Alfa")
    page.locator(PROPS).get_by_role("button", name="Descendre : Alpha", exact=True).click()
    page.wait_for_function("Editor.api('/api/formprep/fields').then(d => d.fields[0].props.choices[0].label === 'Beta')")
    page.wait_for_timeout(1500)  # every write queued has ended
    assert _labels(page) == ["Beta", "Alfa", "Gamma"], (
        f"the name typed before « Descendre » is lost: choices {_labels(page)}")

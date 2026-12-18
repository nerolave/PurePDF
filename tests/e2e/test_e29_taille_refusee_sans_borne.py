"""Step 29, validator (ergonomics): a size refused in the panel says which sizes are allowed.

Defect: in « Préparer », a text field chosen, « Automatique » unticked, the size 200 typed in
« Taille » and validated by Entrée is refused (the engine takes 2 to 144 points,
app/engine/formprep.py MIN_FONT and MAX_FONT) by the generic message « Cette valeur n'est pas
acceptée : vérifiez-la, puis validez de nouveau. » The message does not say what to do: the user
cannot learn the bounds (the input has no maximum either), and retries at random. The same generic
message answers a border width over 12 points and a negative maximum length.

Expected (task of the step: « refus en français qui dit quoi faire », as point 14 does for the
names): the refusal names the allowed sizes (2 to 144 points), or the size is brought to the
nearest allowed one.
"""

from __future__ import annotations

import pytest
from playwright.sync_api import expect

from fixtures import e29_pdfs

MODE = '[role=group][aria-label="Partie du formulaire"]'
TYPES = '[role=toolbar][aria-label="Types de champ"]'
PROPS = "#panel-form .e29-props"


def _size(page):
    return page.evaluate("Editor.api('/api/formprep/fields')")["fields"][0]["props"].get("size")


def test_a_size_refused_names_the_sizes_allowed(page, ui):
    ui.open_bytes(page, "taille.pdf", e29_pdfs.no_field_pdf())
    ui.wait_open(page, "taille.pdf", 1)
    ui.open_task(page, "Formulaire")
    page.locator(MODE).get_by_role("button", name="Préparer", exact=True).click()
    page.locator(TYPES).get_by_role("button", name="Texte", exact=True).click()
    image = page.locator("#page-image").bounding_box()
    page.mouse.click(round(image["x"] + 80), round(image["y"] + 80))
    page.wait_for_function("Editor.api('/api/formprep/fields').then(d => d.fields.length === 1)")
    page.locator(PROPS).get_by_label("Automatique", exact=True).uncheck()
    page.wait_for_function("Editor.api('/api/formprep/fields').then(d => d.fields[0].props.size === 12)")
    size = page.locator(PROPS).get_by_label("Taille", exact=True)
    expect(size).to_be_enabled()
    errors = page.locator("#messages .message.error")
    before = errors.count()

    size.click()
    size.press("Control+a")
    page.keyboard.type("200")
    page.keyboard.press("Enter")
    page.wait_for_timeout(1200)
    if _size(page) == 144:
        return  # brought to the largest size allowed: a conforming answer
    expect(errors).to_have_count(before + 1)
    said = errors.last.inner_text()
    assert "144" in said, f"the refusal of the size 200 does not say the sizes allowed: {said!r}"

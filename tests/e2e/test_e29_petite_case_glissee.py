"""Step 29, validator (ergonomics): a chosen check box or radio button of the default size moves
when its inside is dragged, at the zoom of the opening.

Defect: a Case à cocher or a Bouton radio is created at 14 x 14 points and comes chosen. At the
zoom of the opening (100 %), its eight handles of 9 pixels (app.css, .e29-h) cover every pixel of
its inside: a press anywhere in it lands on a handle, and the drag resizes the field instead of
moving it. Moving a chosen box by the mouse is out of reach.

Expected (recette 29, point 9): « glisser son intérieur le déplace » for every type, the small
box included; the drag from its centre moves the field and keeps its size of 14 x 14.
"""

from __future__ import annotations

from playwright.sync_api import expect

from fixtures import e29_pdfs

MODE = '[role=group][aria-label="Partie du formulaire"]'
TYPES = '[role=toolbar][aria-label="Types de champ"]'
LAYER = "#formprep-layer"


def _fields(page):
    return page.evaluate("Editor.api('/api/formprep/fields')")["fields"]


def _at(page, x, y):
    width = page.evaluate("Editor.state.doc.pages[Editor.state.page].width")
    box = page.locator("#page-image").bounding_box()
    s = box["width"] / width
    return round(box["x"] + x * s), round(box["y"] + y * s)


def test_a_chosen_box_of_14_points_moves_by_its_inside(page, ui):
    ui.open_bytes(page, "case.pdf", e29_pdfs.no_field_pdf())
    ui.wait_open(page, "case.pdf", 1)
    ui.open_task(page, "Formulaire")
    page.locator(MODE).get_by_role("button", name="Préparer", exact=True).click()
    page.locator(TYPES).get_by_role("button", name="Case à cocher", exact=True).click()
    page.mouse.click(*_at(page, 100, 100))
    page.wait_for_function("Editor.api('/api/formprep/fields').then(d => d.fields.length === 1)")
    box = page.locator(f'{LAYER} .e29-field[data-name="Case1"]')
    expect(box).to_have_class("e29-field e29-sel")
    if abs(page.evaluate("Editor.state.zoom") - 1) > 1e-6:
        raise RuntimeError("precondition: the zoom of the opening is 100 %")
    before = _fields(page)[0]["rect"]
    if [round(before[2] - before[0]), round(before[3] - before[1])] != [14, 14]:
        raise RuntimeError(f"precondition: a box of 14 x 14 points, read {before}")

    b = box.bounding_box()
    x, y = round(b["x"] + b["width"] / 2), round(b["y"] + b["height"] / 2)
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x + 30, y + 20, steps=6)
    page.mouse.up()
    page.wait_for_function("(r) => Editor.api('/api/formprep/fields').then(d => JSON.stringify(d.fields[0].rect) !== r)",
                           arg=__import__("json").dumps(before))
    after = _fields(page)[0]["rect"]
    assert [round(after[2] - after[0]), round(after[3] - after[1])] == [14, 14], (
        f"the drag from the centre resized the box instead of moving it: {before} -> {after}")
    assert round(after[0] - before[0]) == 30 and round(after[1] - before[1]) == 20, (before, after)

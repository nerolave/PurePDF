"""Step 30, ergonomics validator round 2: a point typed in a Nombre field the Editor made is read as a thousands mark.

Recette 30, points 9 and 10: a Nombre field of the Editor shows its numbers with a space
between thousands and a comma for decimals (``1 234,50``). In « Remplir », a value either
follows the format and is written in its form, or is refused with the form expected and the
field keeps its value. Since round 2 (fix of B06) the Editor reads its own fields in style 2,
whose declared thousands mark is the point: ``0.125`` typed (the decimal key of a French
numeric keypad gives a point) silently becomes ``125,00`` and ``1.250`` becomes ``1 250,00``,
a value a thousand times too large, with no message, although the field never shows a point.
Round 1 read the point as the decimal mark (``0,13``).

Expected: the value is either read as a decimal (``0,13`` or ``0,12``) or refused with the
form expected, the field keeping its value; never ``125,00``. A precondition raises
RuntimeError, never AssertionError.
"""

from __future__ import annotations

from playwright.sync_api import expect

from fixtures import e29_pdfs

MODE = '[role=group][aria-label="Partie du formulaire"]'
TYPES = '[role=toolbar][aria-label="Types de champ"]'
PROPS = "#panel-form .e29-props"
LIST = "#panel-form .e03-form"


def _until(page, expr, arg=None, timeout=10.0):
    for _ in range(int(timeout * 10)):
        if page.evaluate(expr, arg):
            return
        page.wait_for_timeout(100)
    raise RuntimeError(f"precondition: still false after {timeout} s: {expr}")


def _at(page, x, y):
    width = page.evaluate("Editor.state.doc.pages[Editor.state.page].width")
    box = page.locator("#page-image").bounding_box()
    s = box["width"] / width
    return box["x"] + x * s, box["y"] + y * s


def _value(page, name):
    (f,) = [f for f in page.evaluate("Editor.api('/api/overlay/fields')")["fields"] if f["name"] == name]
    return f["value"]


def test_a_point_typed_in_an_editor_number_field_is_never_read_as_thousands(page, ui):
    ui.open_bytes(page, "nombre.pdf", e29_pdfs.no_field_pdf())
    ui.wait_open(page, "nombre.pdf", 1)
    ui.open_task(page, "Formulaire")
    page.locator(MODE).get_by_role("button", name="Préparer", exact=True).click()
    page.locator(TYPES).get_by_role("button", name="Texte", exact=True).click()
    page.mouse.click(*_at(page, 100, 100))
    _until(page, "Editor.api('/api/formprep/fields').then(d => d.fields.length === 1)")
    page.locator(PROPS).get_by_label("Format", exact=True).select_option("number")
    _until(page, "Editor.api('/api/formprep/fields').then(d => d.fields[0].props.format.type === 'number'"
                 " && d.fields[0].props.format.decimals === 2)")
    name = page.evaluate("Editor.api('/api/formprep/fields')")["fields"][0]["name"]
    page.keyboard.press("Escape")
    page.locator(MODE).get_by_role("button", name="Remplir", exact=True).click()
    control = page.locator(LIST).get_by_label(name, exact=True)
    expect(control).to_be_visible()
    # precondition: the field writes a number in its own form (space, comma)
    control.fill("1234,5")
    control.press("Enter")
    _until(page, "(n) => Editor.api('/api/overlay/fields').then(d => d.fields.some("
                 "f => f.name === n && f.value === '1 234,50'))", arg=name)
    control.fill("0.125")
    control.press("Enter")
    page.wait_for_timeout(1000)
    value = _value(page, name)
    assert value in ("1 234,50", "0,12", "0,13"), f"0.125 typed became {value!r}"

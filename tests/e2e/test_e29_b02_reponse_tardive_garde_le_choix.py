"""Step 29, B02, the category: no late reply (a write, a refresh) changes the field, the panel or
the type pressed that the user chose since, and what was typed is never lost.

* A name typed in the panel of Texte1, not yet validated, then a click on Texte2: the name is
  written for Texte1, and Texte2 stays chosen with its panel.
* A field created by a click, then at once a click on another field before the reply of the
  creation: the field clicked stays chosen, and keeps the focus.
* A field moved by the arrows, then a type pressed before the move is written: the type stays
  pressed and no field is chosen again by the reply.
"""

from __future__ import annotations

from playwright.sync_api import expect

from fixtures import e29_pdfs

MODE = '[role=group][aria-label="Partie du formulaire"]'
TYPES = '[role=toolbar][aria-label="Types de champ"]'
PROPS = "#panel-form .e29-props"
LAYER = "#formprep-layer"


def _fields(page):
    return page.evaluate("Editor.api('/api/formprep/fields')")["fields"]


def _at(page, x, y):
    width = page.evaluate("Editor.state.doc.pages[Editor.state.page].width")
    box = page.locator("#page-image").bounding_box()
    s = box["width"] / width
    return round(box["x"] + x * s), round(box["y"] + y * s)


def _create(page, label, x, y):
    count = len(_fields(page))
    page.locator(TYPES).get_by_role("button", name=label, exact=True).click()
    page.mouse.click(*_at(page, x, y))
    page.wait_for_function("(n) => Editor.api('/api/formprep/fields').then(d => d.fields.length === n)",
                           arg=count + 1)


def _click_box(page, name):
    # the layer is redrawn at each load of the page image (formprep.js, draw): the click goes
    # through the locator, which finds the box again and waits for it to be stable, never through
    # coordinates read once on a node a redraw may have removed (step 33, B23)
    box = page.locator(f'{LAYER} .e29-field[data-name="{name}"]')
    expect(box).to_be_visible()
    height = box.evaluate("(e) => e.getBoundingClientRect().height")
    box.click(position={"x": 20, "y": height / 2})


def _chosen(page):
    return page.evaluate("document.querySelector('#formprep-layer .e29-sel')?.dataset.name ?? null")


def _two_fields(page, ui):
    ui.open_bytes(page, "deux.pdf", e29_pdfs.no_field_pdf())
    ui.wait_open(page, "deux.pdf", 1)
    ui.open_task(page, "Formulaire")
    page.locator(MODE).get_by_role("button", name="Préparer", exact=True).click()
    _create(page, "Texte", 60, 60)
    _create(page, "Texte", 60, 200)
    names = sorted(f["name"] for f in _fields(page))
    if names != ["Texte1", "Texte2"]:
        raise RuntimeError(f"precondition: two text fields expected, read {names}")


def _settled(page):
    page.wait_for_function("Editor.api('/api/document').then(d => d.revision === Editor.state.doc.revision)")
    page.wait_for_timeout(800)


def test_a_name_typed_then_another_field_clicked_is_written_and_the_click_stays(page, ui):
    _two_fields(page, ui)
    _click_box(page, "Texte1")
    name = page.locator(PROPS).get_by_label("Nom", exact=True)
    expect(name).to_have_value("Texte1")
    name.fill("Prenom")
    _click_box(page, "Texte2")
    page.wait_for_function("Editor.api('/api/formprep/fields').then(d => d.fields.some(f => f.name === 'Prenom'))")
    _settled(page)
    faults = []
    if _chosen(page) != "Texte2":
        faults.append(f"the field chosen is {_chosen(page)}, not Texte2")
    shown = page.locator(PROPS).get_by_label("Nom", exact=True).input_value()
    if shown != "Texte2":
        faults.append(f"the panel shows the name {shown!r}, not Texte2")
    assert not faults, faults


def test_a_click_on_a_field_before_the_reply_of_a_creation_stays_chosen(page, ui):
    _two_fields(page, ui)
    page.locator(TYPES).get_by_role("button", name="Texte", exact=True).click()
    # the reply of the creation is held until the click on Texte1 is made
    page.evaluate("""() => {
      const api = Editor.api;
      window.__e29hold = new Promise((go) => { window.__e29go = go; });
      Editor.api = async (path, opts) => {
        const reply = await api(path, opts);
        if (path === '/api/formprep/create') { await window.__e29hold; Editor.api = api; }
        return reply;
      };
    }""")
    page.mouse.click(*_at(page, 60, 400))
    page.wait_for_function("Editor.api('/api/formprep/fields').then(d => d.fields.length === 3)")
    _click_box(page, "Texte1")
    page.wait_for_function("document.querySelector('#formprep-layer .e29-sel')?.dataset.name === 'Texte1'")
    page.evaluate("window.__e29go()")
    _settled(page)
    faults = []
    if _chosen(page) != "Texte1":
        faults.append(f"the field chosen is {_chosen(page)}, not Texte1")
    focused = page.evaluate("document.activeElement?.dataset?.name ?? document.activeElement?.tagName")
    if focused != "Texte1":
        faults.append(f"the focus is on {focused}, not Texte1")
    assert not faults, faults


def test_a_type_pressed_before_the_move_is_written_stays_pressed(page, ui):
    _two_fields(page, ui)
    _click_box(page, "Texte1")
    page.wait_for_function("document.querySelector('#formprep-layer .e29-sel')?.dataset.name === 'Texte1'")
    page.keyboard.press("ArrowRight")
    case = page.locator(TYPES).get_by_role("button", name="Case à cocher", exact=True)
    case.click()
    page.wait_for_function(
        "Editor.api('/api/formprep/fields').then(d => d.fields.some(f => f.name === 'Texte1' && f.rect[0] > 60))")
    _settled(page)
    expect(case).to_have_attribute("aria-pressed", "true")

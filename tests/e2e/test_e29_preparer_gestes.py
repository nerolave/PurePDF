"""Step 29 from the page: « Préparer », its selector, its bar and its gestures (recette 29,
points 1, 3, 4 and 5 to 11).

The page is driven as a user does: the task « Formulaire » of the rail, the selector
« Remplir | Préparer » at the head of its panel, a type of the bar, a click or a drag on the
page, a drag of a field or of one of its handles, the arrows, Suppr, Échap, Ctrl+Z and
Ctrl+Y. Each effect is read on the page (what the user sees) and by GET /api/formprep/fields,
the list the page itself reads (rectangles in points of the unrotated page). The PDF are the
forms of tests/fixtures/e29_pdfs.py. Captures go to EDITEUR_PDF_CAPTURES, by default a folder
captures of the temporary folder of the test.
"""

from __future__ import annotations

import os
from pathlib import Path

import pymupdf
import pytest
from playwright.sync_api import expect

from fixtures import e29_pdfs

MODE = '[role=group][aria-label="Partie du formulaire"]'
TYPES = '[role=toolbar][aria-label="Types de champ"]'
LAYER = "#formprep-layer"
SIZES = {"Texte": (150, 22), "Case à cocher": (14, 14), "Bouton radio": (14, 14),
         "Liste déroulante": (150, 22), "Liste": (150, 60)}
NAMES = {"Texte": "Texte1", "Case à cocher": "Case1", "Bouton radio": "Radio1",
         "Liste déroulante": "Deroulante1", "Liste": "Liste1"}


# ---- helpers -----------------------------------------------------------------------------------

def _captures(tmp_path) -> Path:
    folder = Path(os.environ.get("EDITEUR_PDF_CAPTURES") or tmp_path / "captures")
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def _open(page, ui, data, name="e29.pdf", pages=1):
    ui.open_bytes(page, name, data)
    ui.wait_open(page, name, pages)


def _mode(page, name):
    return page.locator(MODE).get_by_role("button", name=name, exact=True)


def _prepare(page, ui):
    ui.open_task(page, "Formulaire")
    _mode(page, "Préparer").click()
    expect(_mode(page, "Préparer")).to_have_attribute("aria-pressed", "true")
    expect(_mode(page, "Remplir")).to_have_attribute("aria-pressed", "false")


def _type(page, label):
    return page.locator(TYPES).get_by_role("button", name=label, exact=True)


def _fields(page):
    return page.evaluate("Editor.api('/api/formprep/fields')")


def _named(page, name):
    found = [f for f in _fields(page)["fields"] if f["name"] == name]
    assert found, (name, [f["name"] for f in _fields(page)["fields"]])
    return found


def _box(page, name):
    return page.locator(f'{LAYER} .e29-field[data-name="{name}"]')


def _placed(page, locator, what):
    """The place of an element on the screen, once drawn: the layer of the fields is rebuilt after each
    change, so an element read just after a gesture may have no box yet (bounding_box() gives None)."""
    for _ in range(50):
        expect(locator).to_be_visible()
        shown = locator.bounding_box()
        if shown:
            return shown
        page.wait_for_timeout(100)
    raise RuntimeError(f"{what} is never placed on the screen")


def _where(page, name):
    """The place of the box of a field on the screen, once drawn (the layer is rebuilt after each change)."""
    return _placed(page, _box(page, name), f"the box of {name}")


def _doc(page):
    return page.evaluate("Editor.state.doc")


def _go(page, number):
    page.locator(f'.thumb[data-page="{number}"]').click()
    expect(page.locator("#page-image")).to_have_attribute("data-page", str(number))


def _scale(page):
    doc = _doc(page)
    width = doc["pages"][page.evaluate("Editor.state.page")]["width"]
    return page.locator("#page-image").bounding_box()["width"] / width


def _shown(page, field):
    """The rectangle of a field of the engine in points of the displayed page."""
    info = _doc(page)["pages"][field["page"]]
    m = ~pymupdf.Matrix(*info["derotation"])
    r = pymupdf.Rect(field["rect"]) * m
    r.normalize()
    return [r.x0, r.y0, r.x1, r.y1]


def _at(page, x, y):
    """Screen point of the point (x, y) of the displayed page, the viewer scrolled first when the
    point is out of its view or under the zoom pill (its lower 90 pixels)."""
    s = _scale(page)
    box = page.locator("#page-image").bounding_box()
    view = page.locator("#viewer").bounding_box()
    sy = box["y"] + y * s
    if sy < view["y"] + 40 or sy > view["y"] + view["height"] - 90:
        page.evaluate("(d) => { document.getElementById('viewer').scrollTop += d; }",
                      sy - (view["y"] + view["height"] / 2))
        page.wait_for_timeout(250)
        box = page.locator("#page-image").bounding_box()
    return box["x"] + x * s, box["y"] + y * s


def _drag(page, a, b, steps=8):
    page.mouse.move(*a)
    page.mouse.down()
    page.mouse.move(*b, steps=steps)
    page.mouse.up()


def _close(a, b, tol=1.5):
    return all(abs(x - y) <= tol for x, y in zip(a, b))


def _revision(page):
    """The revision of the document as the server says it (the page may not have refreshed yet)."""
    return page.evaluate("Editor.api('/api/document').then(d => d.revision)")


def _wait_count(page, count):
    page.wait_for_function("(n) => Editor.api('/api/formprep/fields').then(d => d.fields.length === n)", arg=count)


def _create_at(page, label, x, y):
    """A click with the type `label` pressed, at the point (x, y) of the displayed page."""
    before = len(_fields(page)["fields"])
    _type(page, label).click()
    page.mouse.click(*_at(page, x, y))
    _wait_count(page, before + 1)
    expect(_type(page, label)).to_have_attribute("aria-pressed", "false")


def _save_as(page, path):
    page.locator("#btn-save-menu").click()
    page.get_by_role("menuitem", name="Enregistrer sous").click()
    page.get_by_label("Chemin du fichier").fill(str(path))
    page.get_by_role("dialog", name="Enregistrer sous").get_by_role("button", name="Valider").click()
    expect(page.locator(".message.success").last).to_contain_text("Document enregistré")


def _undo_label(page):
    return _doc(page)["undo_label"]


def _wait_label(page, label, which="undo"):
    """The step named `label` is the last of the history (or the next to redo), as the page reads it."""
    page.wait_for_function("([l, w]) => Editor.state.doc && Editor.state.doc[w + '_label'] === l", arg=[label, which])


# ---- point 1: the selector ---------------------------------------------------------------------

def test_selector_heads_the_panel_reached_by_keyboard_in_both_themes(page, ui, tmp_path):
    _open(page, ui, e29_pdfs.other_software_form(), pages=3)
    ui.open_task(page, "Formulaire")
    selector = page.locator("#panel-form").locator(MODE)
    expect(selector).to_be_visible()
    expect(_mode(page, "Remplir")).to_have_attribute("aria-pressed", "true")
    expect(_mode(page, "Préparer")).to_have_attribute("aria-pressed", "false")
    # at the head of the panel, above the list of « Remplir » and its help
    list_top = page.locator("#panel-form .e03-form").bounding_box()["y"]
    tip_top = page.locator("#panel-form .panel-tip").bounding_box()["y"]
    head = page.locator("#panel-form > .ph").bounding_box()
    sel = selector.bounding_box()
    assert head["y"] + head["height"] <= sel["y"] + 1 and sel["y"] + sel["height"] <= min(list_top, tip_top) + 1
    # the keyboard: Tab reaches each part, Espace and Entrée choose it
    _mode(page, "Remplir").focus()
    page.keyboard.press("Tab")
    assert page.evaluate("document.activeElement.textContent") == "Préparer"
    page.keyboard.press("Space")
    expect(_mode(page, "Préparer")).to_have_attribute("aria-pressed", "true")
    page.keyboard.press("Shift+Tab")
    page.keyboard.press("Enter")
    expect(_mode(page, "Remplir")).to_have_attribute("aria-pressed", "true")
    # legible in both themes: the chosen part takes the accent, the other the text colour
    folder = _captures(tmp_path)
    for theme in ("clair", "sombre"):
        if page.evaluate("document.documentElement.dataset.theme") != theme:
            page.locator("#btn-theme").click()
            expect(page.locator("html")).to_have_attribute("data-theme", theme)
        on = _mode(page, "Remplir").evaluate("b => [getComputedStyle(b).backgroundColor, getComputedStyle(b).color]")
        off = _mode(page, "Préparer").evaluate("b => [getComputedStyle(b).backgroundColor, getComputedStyle(b).color]")
        assert on[0] != off[0] and on[1] != on[0] and off[1] != "rgba(0, 0, 0, 0)", (theme, on, off)
        box = selector.bounding_box()
        page.screenshot(path=str(folder / f"e29-selecteur-{theme}.png"),
                        clip={"x": box["x"] - 8, "y": box["y"] - 8, "width": box["width"] + 16, "height": box["height"] + 16})


def test_a_pdf_without_field_keeps_the_selector_and_proposes_preparer(page, ui):
    _open(page, ui, e29_pdfs.no_field_pdf())
    ui.open_task(page, "Formulaire")
    expect(page.locator(MODE)).to_be_visible()
    expect(_mode(page, "Remplir")).to_have_attribute("aria-pressed", "true")
    expect(page.locator("#panel-form")).to_contain_text("Ce document n'a aucun champ de formulaire.")
    expect(page.locator("#panel-form")).to_contain_text("Choisissez « Préparer » pour en créer.")
    page.locator("#panel-form").get_by_role("button", name="Créer des champs").click()
    expect(_mode(page, "Préparer")).to_have_attribute("aria-pressed", "true")
    expect(page.locator(TYPES)).to_be_visible()


# ---- point 3: two distinct parts ---------------------------------------------------------------

def test_preparer_hides_the_fill_controls_and_draws_every_field(page, ui):
    _open(page, ui, e29_pdfs.other_software_form(), pages=3)
    ui.open_task(page, "Formulaire")
    expect(page.locator("#form-layer .e08f-field").first).to_be_visible()
    shown_before = page.locator("#form-layer .e08f-field").count()
    _mode(page, "Préparer").click()
    # no control of « Remplir » on the page nor in the panel
    expect(page.locator("#form-layer")).to_be_hidden()
    expect(page.locator("#panel-form .e03-form")).to_be_hidden()
    expect(page.locator("#panel-form .panel-tip")).to_be_hidden()
    # every widget of the displayed page, a field of the PDF included, dashed with its name
    on_page = [f for f in _fields(page)["fields"] if f["page"] == 0]
    expect(page.locator(f"{LAYER} .e29-field")).to_have_count(len(on_page))
    for f in on_page:
        box = _box(page, f["name"]).filter(has=page.locator(".e29-name"))
        expect(box.first).to_be_visible()
        expect(box.first.locator(".e29-name")).to_have_text(f["name"])
        assert box.first.evaluate("b => getComputedStyle(b).borderTopStyle") == "dashed"
    # a click selects it: orange, eight handles
    target = _box(page, "client.nom")
    target.click()
    expect(target).to_have_attribute("aria-pressed", "true")
    expect(target.locator(".e29-h")).to_have_count(8)
    assert target.evaluate("b => getComputedStyle(b).borderTopColor") == "rgb(232, 89, 12)"
    other = _box(page, "Texte1")
    assert other.evaluate("b => getComputedStyle(b).borderTopColor") == "rgb(31, 95, 214)"
    # the frame lies on the rectangle where « Remplir » draws the control of the same field
    shown = other.bounding_box()
    control = page.evaluate("""() => { const l = document.getElementById('form-layer');
        const c = l.querySelector('[aria-label="Texte1"]');
        return [parseFloat(c.style.left), parseFloat(c.style.top), parseFloat(c.style.width), parseFloat(c.style.height)]; }""")
    mine = other.evaluate("b => [parseFloat(b.style.left), parseFloat(b.style.top), parseFloat(b.style.width), parseFloat(b.style.height)]")
    assert _close(mine, control, 0.6), (mine, control, shown)
    # back to « Remplir »: the controls of the page come back, without reloading the document
    revision = _revision(page)
    _mode(page, "Remplir").click()
    expect(page.locator("#form-layer .e08f-field")).to_have_count(shown_before)
    expect(page.locator("#form-layer .e08f-field").first).to_be_visible()
    expect(page.locator(f"{LAYER}")).to_be_hidden()
    assert _revision(page) == revision


def test_a_field_created_comes_back_in_remplir_without_reloading(page, ui):
    _open(page, ui, e29_pdfs.no_field_pdf())
    _prepare(page, ui)
    opened = page.evaluate("performance.getEntriesByType('navigation').length")
    _create_at(page, "Texte", 100, 200)
    _mode(page, "Remplir").click()
    expect(page.locator('#form-layer .e08f-field[aria-label="Texte1"]')).to_be_visible()
    expect(page.locator("#panel-form .e03-form")).to_contain_text("Texte1")
    page.locator('#form-layer .e08f-field[aria-label="Texte1"]').fill("Bonjour")
    page.keyboard.press("Enter")
    page.wait_for_function(
        "Editor.api('/api/overlay/fields').then(d => d.fields.some(f => f.name === 'Texte1' && f.value === 'Bonjour'))")
    assert page.evaluate("performance.getEntriesByType('navigation').length") == opened


def test_leaving_the_task_or_opening_a_document_gives_remplir_back(page, ui):
    _open(page, ui, e29_pdfs.other_software_form(), pages=3)
    _prepare(page, ui)
    _type(page, "Texte").click()
    ui.open_task(page, "Ajouter")
    ui.open_task(page, "Formulaire")
    expect(_mode(page, "Remplir")).to_have_attribute("aria-pressed", "true")
    expect(page.locator("#form-layer .e08f-field").first).to_be_visible()
    assert page.evaluate("document.getElementById('app-frame').dataset.formprepType") is None
    _mode(page, "Préparer").click()
    for label in SIZES:
        expect(_type(page, label)).to_have_attribute("aria-pressed", "false")
    _open(page, ui, e29_pdfs.no_field_pdf(), name="autre.pdf")
    expect(_mode(page, "Remplir")).to_have_attribute("aria-pressed", "true")
    expect(page.locator(LAYER)).to_be_hidden()


def test_a_tool_of_another_task_never_creates_a_field(page, ui):
    _open(page, ui, e29_pdfs.no_field_pdf())
    _prepare(page, ui)
    _type(page, "Texte").click()
    # the tool « Texte » of the task Ajouter, used on the page
    ui.command(page, "Texte").click()
    page.mouse.click(*_at(page, 200, 300))
    expect(page.locator(".e03-text")).to_be_visible()
    page.keyboard.press("Escape")
    page.wait_for_timeout(300)
    assert _fields(page)["fields"] == []
    ui.open_task(page, "Formulaire")
    expect(_mode(page, "Remplir")).to_have_attribute("aria-pressed", "true")


# ---- point 4: XFA and protection ----------------------------------------------------------------

@pytest.mark.parametrize("maker, said", [
    (e29_pdfs.xfa_form, "XFA"),
    (e29_pdfs.protected_form, "protection"),
])
def test_xfa_and_protected_forms_say_why_and_take_no_gesture(page, ui, maker, said):
    pages = 1 if maker is e29_pdfs.xfa_form else 3
    _open(page, ui, maker(), pages=pages)
    _prepare(page, ui)
    reply = _fields(page)
    assert reply["editable"] is False and reply["reason"]
    note = page.locator("#panel-form .e29-prep [role=note]")
    expect(note).to_be_visible()
    expect(note).to_contain_text(said)
    expect(page.locator(TYPES)).to_be_hidden()
    expect(page.locator(f"{LAYER} .e29-field")).to_have_count(0)
    revision = _revision(page)
    page.mouse.click(*_at(page, 100, 100))
    page.keyboard.press("Delete")
    page.wait_for_timeout(300)
    assert _revision(page) == revision and _fields(page)["fields"] == reply["fields"]


# ---- point 5: the bar of the types ---------------------------------------------------------------

def test_bar_of_five_types_one_pressed_at_a_time(page, ui, tmp_path):
    _open(page, ui, e29_pdfs.no_field_pdf())
    _prepare(page, ui)
    labels = page.locator(TYPES).get_by_role("button").all_inner_texts()
    # step 30 (recette 30, point 6) adds Date and Signature after the five types of step 29
    assert [t.strip() for t in labels] == list(SIZES) + ["Date", "Signature"]
    for label in [*SIZES, "Date", "Signature"]:
        assert _type(page, label).locator("svg use").get_attribute("href").startswith("#i-f")
    _type(page, "Texte").click()
    expect(_type(page, "Texte")).to_have_attribute("aria-pressed", "true")
    assert page.locator("#page-image").evaluate("i => getComputedStyle(i).cursor") == "crosshair"
    _type(page, "Liste").click()
    pressed = [label for label in SIZES if _type(page, label).get_attribute("aria-pressed") == "true"]
    assert pressed == ["Liste"]
    _type(page, "Liste").click()
    expect(_type(page, "Liste")).to_have_attribute("aria-pressed", "false")
    assert page.locator("#page-image").evaluate("i => getComputedStyle(i).cursor") != "crosshair"
    _type(page, "Case à cocher").click()
    page.keyboard.press("Escape")
    expect(_type(page, "Case à cocher")).to_have_attribute("aria-pressed", "false")
    folder = _captures(tmp_path)
    for theme in ("clair", "sombre"):
        if page.evaluate("document.documentElement.dataset.theme") != theme:
            page.locator("#btn-theme").click()
            expect(page.locator("html")).to_have_attribute("data-theme", theme)
        _type(page, "Texte").click()
        box = page.locator(TYPES).bounding_box()
        page.screenshot(path=str(folder / f"e29-barre-{theme}.png"),
                        clip={"x": box["x"] - 8, "y": box["y"] - 8, "width": box["width"] + 16, "height": box["height"] + 16})
        _type(page, "Texte").click()


# ---- points 6 and 7: creation --------------------------------------------------------------------

def test_a_drag_creates_the_field_on_its_rectangle_orange_while_drawn(page, ui):
    _open(page, ui, e29_pdfs.no_field_pdf())
    _prepare(page, ui)
    _type(page, "Texte").click()
    a, b = _at(page, 100, 150), _at(page, 300, 190)
    page.mouse.move(*a)
    page.mouse.down()
    page.mouse.move(*b, steps=6)
    draft = page.locator(f"{LAYER} .e29-draft")
    expect(draft).to_be_visible()
    assert draft.evaluate("d => getComputedStyle(d).borderTopColor") == "rgb(232, 89, 12)"
    page.mouse.up()
    _wait_count(page, 1)
    field = _named(page, "Texte1")[0]
    assert field["kind"] == "text"
    assert _close(_shown(page, field), [100, 150, 300, 190]), field["rect"]
    expect(_box(page, "Texte1")).to_have_attribute("aria-pressed", "true")
    _wait_label(page, "Créer le champ Texte1")


def test_a_click_poses_each_type_at_its_default_size_with_its_free_name(page, ui):
    _open(page, ui, e29_pdfs.no_field_pdf())
    _prepare(page, ui)
    for i, label in enumerate(SIZES):
        _create_at(page, label, 60, 120 + 80 * i)
        field = _named(page, NAMES[label])[0]
        w, h = SIZES[label]
        assert _close(_shown(page, field), [60, 120 + 80 * i, 60 + w, 120 + 80 * i + h]), (label, field["rect"])
        expect(_box(page, NAMES[label])).to_have_attribute("aria-pressed", "true")
    # a rectangle smaller than 6 points on a side counts as a click
    _type(page, "Texte").click()
    _drag(page, _at(page, 300, 500), _at(page, 304, 503), steps=3)
    _wait_count(page, 6)
    assert _close(_shown(page, _named(page, "Texte2")[0]), [300, 500, 450, 522])


def test_the_free_number_counts_the_fields_of_the_pdf(page, ui):
    # the form holds « Texte1 »: the first text field created is « Texte2 »
    _open(page, ui, e29_pdfs.other_software_form(), pages=3)
    _prepare(page, ui)
    _create_at(page, "Texte", 300, 700)
    assert _named(page, "Texte2")[0]["kind"] == "text"
    _create_at(page, "Case à cocher", 300, 760)
    assert _named(page, "Case1")[0]["kind"] == "checkbox"


def test_a_field_that_would_leave_the_page_is_brought_back(page, ui):
    _open(page, ui, e29_pdfs.no_field_pdf())
    _prepare(page, ui)
    info = _doc(page)["pages"][0]
    _create_at(page, "Liste", info["width"] - 20, info["height"] - 10)
    r = _shown(page, _named(page, "Liste1")[0])
    assert r[2] <= info["width"] + 0.5 and r[3] <= info["height"] + 0.5
    assert _close([r[2] - r[0], r[3] - r[1]], [150, 60])


# ---- point 8: rotated pages ----------------------------------------------------------------------

@pytest.mark.parametrize("number", [1, 2, 3])
def test_on_a_rotated_page_the_field_lands_where_drawn_and_reads_upright(page, ui, number, tmp_path):
    _open(page, ui, e29_pdfs.rotated_pages_pdf(), pages=4)
    _prepare(page, ui)
    _go(page, number)
    assert _doc(page)["pages"][number]["rotation"] == 90 * number
    _type(page, "Texte").click()
    _drag(page, _at(page, 80, 120), _at(page, 280, 150))
    _wait_count(page, 1)
    field = _named(page, "Texte1")[0]
    assert field["page"] == number
    assert _close(_shown(page, field), [80, 120, 280, 150]), field["rect"]
    # drawn at the same place on the screen, wide on the screen
    shown = _where(page, "Texte1")
    a, b = _at(page, 80, 120), _at(page, 280, 150)
    assert abs(shown["x"] - a[0]) < 3 and abs(shown["y"] - a[1]) < 3 and shown["width"] > shown["height"] * 3
    # in « Remplir » the control lies there, upright, and takes the text typed
    _mode(page, "Remplir").click()
    control = page.locator('#form-layer .e08f-field[aria-label="Texte1"]')
    box = control.bounding_box()
    assert abs(box["x"] - a[0]) < 3 and abs(box["y"] - a[1]) < 3 and box["width"] > box["height"] * 3
    control.fill("Droit")
    page.keyboard.press("Enter")
    page.wait_for_function(
        "Editor.api('/api/overlay/fields').then(d => d.fields.some(f => f.name === 'Texte1' && f.value === 'Droit'))")
    # the engine turned the field with its page (/MK /R), so its text reads upright on the screen
    target = tmp_path / f"tourne-{number}.pdf"
    _save_as(page, target)
    doc = pymupdf.open(target)
    w = next(doc[number].widgets())
    assert w.field_value == "Droit"
    assert doc.xref_get_key(w.xref, "MK/R")[1] == str(90 * number)


# ---- point 9: move, resize, arrows -------------------------------------------------------------

def test_drag_moves_a_handle_resizes_never_below_six_points_nor_out_of_the_page(page, ui):
    _open(page, ui, e29_pdfs.no_field_pdf())
    _prepare(page, ui)
    _create_at(page, "Texte", 100, 200)
    start = _shown(page, _named(page, "Texte1")[0])
    s = _scale(page)
    box = _where(page, "Texte1")
    centre = (box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    _drag(page, centre, (centre[0] + 50 * s, centre[1] + 30 * s))
    _wait_label(page, "Déplacer le champ Texte1")
    moved = _shown(page, _named(page, "Texte1")[0])
    assert _close(moved, [start[0] + 50, start[1] + 30, start[2] + 50, start[3] + 30]), moved
    expect(_box(page, "Texte1")).to_have_attribute("aria-pressed", "true")
    # dragged beyond the top left corner of the page (onto the thumbnails): it stays in the page
    page.evaluate("document.getElementById('viewer').scrollTop = 0")
    page.wait_for_timeout(250)
    box = _where(page, "Texte1")
    image = page.locator("#page-image").bounding_box()
    centre = (box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    _drag(page, centre, (image["x"] - 60, max(4, image["y"] - 30)), steps=12)
    page.wait_for_function("() => Editor.api('/api/formprep/fields').then(d => d.fields[0].rect[0] < 1)")
    r = _shown(page, _named(page, "Texte1")[0])
    assert r[0] >= -0.5 and r[1] >= -0.5 and _close([r[0], r[1]], [0, 0], 1), r
    # the south east handle, pulled far up and left: 6 points at least
    handle = _box(page, "Texte1").locator('.e29-h[data-h="se"]')
    hb = _placed(page, handle, "the south east handle of Texte1")
    _drag(page, (hb["x"] + hb["width"] / 2, hb["y"] + hb["height"] / 2), (image["x"] - 40, max(4, image["y"] - 20)))
    _wait_label(page, "Redimensionner le champ Texte1")
    small = _shown(page, _named(page, "Texte1")[0])
    assert _close([small[0], small[1]], [0, 0], 1) and _close([small[2] - small[0], small[3] - small[1]], [6, 6], 0.6)


def test_arrows_move_by_one_and_ten_points_as_one_step_never_while_typing(page, ui):
    _open(page, ui, e29_pdfs.no_field_pdf())
    _prepare(page, ui)
    _create_at(page, "Texte", 100, 200)
    start = _shown(page, _named(page, "Texte1")[0])
    created = _revision(page)
    for key in ("ArrowRight", "ArrowRight", "ArrowRight", "Shift+ArrowDown", "ArrowLeft"):
        page.keyboard.press(key)
    _wait_label(page, "Déplacer le champ Texte1")
    moved = _shown(page, _named(page, "Texte1")[0])
    assert _close(moved, [start[0] + 2, start[1] + 10, start[2] + 2, start[3] + 10], 0.3), moved
    assert _revision(page) == created + 1  # one write for the whole burst
    page.keyboard.press("Control+z")
    _wait_label(page, "Créer le champ Texte1")
    assert _close(_shown(page, _named(page, "Texte1")[0]), start, 0.3)
    # in an input of the panel the arrows move the caret, never the field
    name = page.locator("#panel-form .e29-props").get_by_label("Nom", exact=True)
    name.click()
    page.keyboard.press("ArrowLeft")
    page.keyboard.press("Shift+ArrowLeft")
    page.wait_for_timeout(1200)
    assert _close(_shown(page, _named(page, "Texte1")[0]), start, 0.3)


# ---- point 10: Suppr -------------------------------------------------------------------------------

def test_delete_removes_the_field_chosen_never_while_typing_and_radio_one_by_one(page, ui):
    _open(page, ui, e29_pdfs.no_field_pdf())
    _prepare(page, ui)
    _create_at(page, "Texte", 100, 100)
    name = page.locator("#panel-form .e29-props").get_by_label("Nom", exact=True)
    name.click()
    page.keyboard.press("End")
    page.keyboard.press("Delete")
    page.wait_for_timeout(300)
    assert len(_fields(page)["fields"]) == 1
    _box(page, "Texte1").click()
    page.keyboard.press("Delete")
    _wait_count(page, 0)
    _wait_label(page, "Supprimer le champ Texte1")
    # radio buttons: a new one joins the group of the one chosen; Suppr removes one button
    _create_at(page, "Bouton radio", 100, 300)
    _create_at(page, "Bouton radio", 140, 300)
    _create_at(page, "Bouton radio", 180, 300)
    radios = _named(page, "Radio1")
    assert len(radios) == 3 and {f["widgets"] for f in radios} == {3}
    page.keyboard.press("Delete")
    _wait_count(page, 2)
    assert {f["widgets"] for f in _named(page, "Radio1")} == {2}
    _box(page, "Radio1").first.click()
    page.keyboard.press("Delete")
    _wait_count(page, 1)
    _box(page, "Radio1").first.click()
    page.keyboard.press("Delete")
    _wait_count(page, 0)


# ---- point 11: one step per gesture, Ctrl+Z and Ctrl+Y ---------------------------------------------

def test_undo_and_redo_by_keys_keep_the_field_chosen(page, ui):
    _open(page, ui, e29_pdfs.no_field_pdf())
    _prepare(page, ui)
    _create_at(page, "Texte", 100, 200)
    start = _shown(page, _named(page, "Texte1")[0])
    box = _where(page, "Texte1")
    s = _scale(page)
    centre = (box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    _drag(page, centre, (centre[0] + 40 * s, centre[1]))
    _wait_label(page, "Déplacer le champ Texte1")
    assert _doc(page)["redo_label"] is None
    page.keyboard.press("Control+z")
    _wait_label(page, "Déplacer le champ Texte1", "redo")
    assert _close(_shown(page, _named(page, "Texte1")[0]), start, 0.3)
    expect(_box(page, "Texte1")).to_have_attribute("aria-pressed", "true")
    page.keyboard.press("Control+y")
    _wait_label(page, "Déplacer le champ Texte1")
    assert _close(_shown(page, _named(page, "Texte1")[0]), [start[0] + 40, start[1], start[2] + 40, start[3]])
    expect(_box(page, "Texte1")).to_have_attribute("aria-pressed", "true")
    # a property typed: one step when validated, and Ctrl+Z in its input stays the undo of the typing
    tip = page.locator("#panel-form .e29-props").get_by_label("Info-bulle", exact=True)
    tip.click()
    page.keyboard.type("Votre nom")
    page.keyboard.press("Control+z")
    assert _doc(page)["undo_label"] == "Déplacer le champ Texte1"
    tip.fill("Votre nom")
    page.keyboard.press("Enter")
    _wait_label(page, "Modifier le champ Texte1")
    revision = _revision(page)
    page.keyboard.press("Tab")
    page.wait_for_timeout(300)
    assert _revision(page) == revision
    assert _named(page, "Texte1")[0]["props"]["tooltip"] == "Votre nom"

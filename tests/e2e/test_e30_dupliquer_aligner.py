"""Step 30 from the page: copy, choose several fields, move, delete, align, spread (recette 30, points 11 to 15).

The page is driven as a user does in « Préparer »: Ctrl+drag a field (an outline follows the
mouse), « Créer des copies » of the panel, Maj+click and the lasso, a drag or the arrows on a
block, Suppr, the buttons Aligner and Répartir. Each effect is read on the page (frames of the
layer) and by GET /api/formprep/fields; each gesture is one step of « Annuler ». A page turned by
90 degrees proves that the directions are those of the screen.
"""

from __future__ import annotations

import os
from pathlib import Path

import pymupdf
from playwright.sync_api import expect

MODE = '[role=group][aria-label="Partie du formulaire"]'
PROPS = "#panel-form .e29-props"
ERRORS = "#messages .message.error"


def _until(page, expr, arg=None, timeout=10.0):
    """Poll `expr` until true. It may return a promise (Editor.api): page.wait_for_function takes
    a pending promise for a truthy value and returns at once, page.evaluate awaits it."""
    for _ in range(int(timeout * 10)):
        if page.evaluate(expr, arg):
            return
        page.wait_for_timeout(100)
    raise AssertionError(f"still false after {timeout} s: {expr}")


def _pdf(rects, rotation=0) -> bytes:
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    for name, rect in rects.items():
        w = pymupdf.Widget()
        w.field_type = pymupdf.PDF_WIDGET_TYPE_TEXT
        w.field_name = name
        w.rect = pymupdf.Rect(rect)
        page.add_widget(w)
    if rotation:
        page.set_rotation(rotation)
    data = doc.tobytes()
    doc.close()
    return data


def _captures(tmp_path) -> Path:
    folder = Path(os.environ.get("EDITEUR_PDF_CAPTURES") or tmp_path / "captures")
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def _shoot(page, tmp_path, locator, name):
    folder = _captures(tmp_path)
    for theme in ("clair", "sombre"):
        if page.evaluate("document.documentElement.dataset.theme") != theme:
            page.locator("#btn-theme").click()
            expect(page.locator("html")).to_have_attribute("data-theme", theme)
        locator.screenshot(path=str(folder / f"{name}-{theme}.png"))


def _open(page, ui, data, name="champs.pdf"):
    ui.open_bytes(page, name, data)
    ui.wait_open(page, name, 1)
    ui.open_task(page, "Formulaire")
    page.locator(MODE).get_by_role("button", name="Préparer", exact=True).click()
    page.wait_for_function("document.querySelectorAll('.e29-field').length > 0")


def _box(page, name):
    return page.locator(f'.e29-field[data-name="{name}"]')


def _fields(page):
    return {f["name"]: f["rect"] for f in page.evaluate("Editor.api('/api/formprep/fields')")["fields"]}


def _wait_fields(page, count):
    _until(page, "(n) => Editor.api('/api/formprep/fields').then(d => d.fields.length === n)", arg=count)


def _wait_rect(page, name, index, value):
    _until(
        page,
        "([n, i, v]) => Editor.api('/api/formprep/fields').then(d => d.fields.some("
        "f => f.name === n && Math.abs(f.rect[i] - v) < 0.6))", arg=[name, index, value])


def _scale(page):
    width = page.evaluate("Editor.state.doc.pages[Editor.state.page].width")
    return page.locator("#page-image").bounding_box()["width"] / width


def _at(page, x, y):
    box = page.locator("#page-image").bounding_box()
    s = _scale(page)
    return box["x"] + x * s, box["y"] + y * s


def _centre(page, name):
    b = _box(page, name).bounding_box()
    return b["x"] + b["width"] / 2, b["y"] + b["height"] / 2


def _settled(page, name):
    """The frame of `name` once it stays the same for 300 ms (after a write, the layer is redrawn)."""
    last = None
    for _ in range(50):
        b = _box(page, name).bounding_box()  # None while the layer is hidden for a redraw
        if b is not None and b == last:
            return b
        last = b
        page.wait_for_timeout(300)
    raise RuntimeError(f"precondition: the frame of {name} settles")


def _selected(page):
    return page.locator(".e29-field.e29-sel")


def _undo(page):
    """« Annuler », then the selection let go (a click on a field of the selection keeps it)."""
    page.locator("#btn-undo").click()
    page.keyboard.press("Escape")
    expect(_selected(page)).to_have_count(0)


def _near(a, b, tol=0.6):
    return all(abs(x - y) < tol for x, y in zip(a, b))


def test_ctrl_drag_copies_with_an_outline_and_one_step(page, ui):
    _open(page, ui, _pdf({"a": [100, 100, 200, 122]}))
    _box(page, "a").click()
    s = _scale(page)
    x, y = _centre(page, "a")
    before = _box(page, "a").bounding_box()
    page.keyboard.down("Control")
    page.mouse.move(x, y)
    page.mouse.down()
    for i in range(1, 7):
        page.mouse.move(x, y + i * 10 * s)
    # an outline follows the mouse, the field stays where it is
    ghost = page.locator(".e30-ghost")
    expect(ghost).to_have_count(1)
    g = ghost.bounding_box()
    assert abs(g["y"] - (before["y"] + 60 * s)) < 2 and abs(g["x"] - before["x"]) < 2, (g, before)
    assert _box(page, "a").bounding_box() == before
    page.mouse.up()
    page.keyboard.up("Control")
    expect(ghost).to_have_count(0)
    _wait_fields(page, 2)
    rects = _fields(page)
    assert _near(rects["a"], [100, 100, 200, 122])
    (copy,) = [r for n, r in rects.items() if n != "a"]
    assert _near(copy, [100, 160, 200, 182], 1), copy
    # the copy is chosen; one « Annuler » takes it back
    expect(_selected(page)).to_have_count(1)
    assert _selected(page).get_attribute("data-name") != "a"
    _undo(page)
    _wait_fields(page, 1)


def test_create_copies_down_and_right_and_the_refusal_when_they_do_not_fit(page, ui):
    _open(page, ui, _pdf({"a": [100, 100, 200, 122]}))
    _box(page, "a").click()
    panel = page.locator(PROPS)
    expect(panel.get_by_role("heading", name="Créer des copies")).to_be_visible()
    step = panel.get_by_label("Pas des copies (points)", exact=True)
    expect(step).to_have_value("22")
    panel.get_by_label("Nombre de copies", exact=True).fill("3")
    panel.get_by_role("button", name="Créer les copies").click()
    _wait_fields(page, 4)
    rects = sorted(_fields(page).values(), key=lambda r: r[1])
    for i, r in enumerate(rects):
        assert _near(r, [100, 100 + 22 * i, 200, 122 + 22 * i]), rects
    _undo(page)
    _wait_fields(page, 1)
    _box(page, "a").click()
    panel.get_by_label("Direction", exact=True).select_option("right")
    expect(step).to_have_value("100")
    step.fill("120")
    panel.get_by_label("Nombre de copies", exact=True).fill("2")
    panel.get_by_role("button", name="Créer les copies").click()
    _wait_fields(page, 3)
    xs = sorted(r[0] for r in _fields(page).values())
    assert all(abs(a - b) < 0.6 for a, b in zip(xs, [100, 220, 340])), xs
    _undo(page)
    _wait_fields(page, 1)
    # too many to fit: refused, the sentence says how many fit, nothing is created
    _box(page, "a").click()
    panel.get_by_label("Direction", exact=True).select_option("right")
    panel.get_by_label("Nombre de copies", exact=True).fill("50")
    panel.get_by_role("button", name="Créer les copies").click()
    expect(page.locator(ERRORS).first).to_contain_text("copies tiennent dans la page")
    assert "Seules 3 copies" in page.locator(ERRORS).first.inner_text()
    page.wait_for_timeout(300)
    assert len(_fields(page)) == 1


def test_shift_click_and_the_lasso_choose_several_fields(page, ui, tmp_path):
    _open(page, ui, _pdf({"a": [100, 100, 200, 122], "b": [260, 150, 340, 172], "c": [150, 230, 210, 252]}))
    _box(page, "a").click()
    _box(page, "b").click(modifiers=["Shift"])
    expect(_selected(page)).to_have_count(2)
    assert "e30-ref" in _box(page, "a").get_attribute("class")
    assert "e30-ref" not in _box(page, "b").get_attribute("class")
    expect(page.locator(".e29-h")).to_have_count(0)  # no handles on a multiple selection
    panel = page.locator(PROPS)
    expect(panel).to_contain_text("2 champs sélectionnés")
    expect(panel.get_by_role("button", name="Aligner à gauche")).to_be_visible()
    expect(panel).to_contain_text("Choisissez au moins trois champs pour les répartir")
    _box(page, "b").click(modifiers=["Shift"])
    expect(_selected(page)).to_have_count(1)
    page.keyboard.press("Escape")
    expect(_selected(page)).to_have_count(0)
    # the lasso, from an empty place: the fields it touches (c only partly inside)
    page.mouse.move(*_at(page, 60, 60))
    page.mouse.down()
    page.mouse.move(*_at(page, 150, 150))
    expect(page.locator(".e30-lasso")).to_be_visible()
    page.mouse.move(*_at(page, 300, 240))
    page.mouse.up()
    expect(page.locator(".e30-lasso")).to_have_count(0)
    expect(_selected(page)).to_have_count(3)
    expect(panel.get_by_role("button", name="Répartir horizontalement")).to_be_visible()
    _shoot(page, tmp_path, page.locator("#viewer"), "e30-multi-selection")
    _shoot(page, tmp_path, page.locator("#side"), "e30-panneau-aligner")
    # a lasso with Maj adds; without, it starts again
    page.keyboard.press("Escape")
    page.mouse.move(*_at(page, 60, 60))
    page.mouse.down()
    page.mouse.move(*_at(page, 220, 130))
    page.mouse.up()
    expect(_selected(page)).to_have_count(1)
    page.keyboard.down("Shift")
    page.mouse.move(*_at(page, 140, 220))
    page.mouse.down()
    page.mouse.move(*_at(page, 230, 270))
    page.mouse.up()
    page.keyboard.up("Shift")
    expect(_selected(page)).to_have_count(2)
    assert sorted(_selected(page).evaluate_all("l => l.map(e => e.dataset.name)")) == ["a", "c"]


def test_a_block_moves_by_drag_and_arrows_and_suppr_deletes_it(page, ui):
    _open(page, ui, _pdf({"a": [100, 100, 200, 122], "b": [100, 160, 200, 182], "c": [300, 300, 380, 322]}))
    _box(page, "a").click()
    _box(page, "b").click(modifiers=["Shift"])
    s = _scale(page)
    x, y = _centre(page, "b")
    page.mouse.move(x, y)
    page.mouse.down()
    for i in range(1, 5):
        page.mouse.move(x + i * 10 * s, y)
    page.mouse.up()
    _wait_rect(page, "a", 0, 140)
    rects = _fields(page)
    assert _near(rects["a"], [140, 100, 240, 122]) and _near(rects["b"], [140, 160, 240, 182]), rects
    assert _near(rects["c"], [300, 300, 380, 322])
    expect(_selected(page)).to_have_count(2)
    _undo(page)
    _wait_rect(page, "a", 0, 100)
    assert _near(_fields(page)["b"], [100, 160, 200, 182])
    _box(page, "a").click()
    _box(page, "b").click(modifiers=["Shift"])
    for _ in range(3):
        page.keyboard.press("ArrowRight")
    page.keyboard.press("Shift+ArrowDown")
    _wait_rect(page, "b", 1, 170)
    rects = _fields(page)
    assert _near(rects["a"], [103, 110, 203, 132]) and _near(rects["b"], [103, 170, 203, 192]), rects
    page.keyboard.press("Delete")
    _wait_fields(page, 1)
    assert list(_fields(page)) == ["c"]
    _undo(page)
    _wait_fields(page, 3)


def test_align_and_spread_follow_the_first_field_chosen(page, ui):
    _open(page, ui, _pdf({"a": [100, 100, 200, 122], "b": [150, 150, 230, 172], "c": [120, 300, 180, 322]}))
    _box(page, "a").click()
    _box(page, "b").click(modifiers=["Shift"])
    _box(page, "c").click(modifiers=["Shift"])
    panel = page.locator(PROPS)
    panel.get_by_role("button", name="Aligner à droite").click()
    _wait_rect(page, "c", 2, 200)
    rects = _fields(page)
    assert all(abs(r[2] - 200) < 0.6 for r in rects.values()), rects
    assert _near(rects["a"], [100, 100, 200, 122])  # the reference stays
    _undo(page)
    _wait_rect(page, "c", 2, 180)
    _box(page, "a").click()
    _box(page, "b").click(modifiers=["Shift"])
    _box(page, "c").click(modifiers=["Shift"])
    panel.get_by_role("button", name="Aligner au milieu").click()
    _wait_rect(page, "c", 1, 100)
    assert all(abs((r[1] + r[3]) / 2 - 111) < 0.6 for r in _fields(page).values())
    _undo(page)
    _wait_rect(page, "c", 1, 300)
    _box(page, "a").click()
    _box(page, "b").click(modifiers=["Shift"])
    _box(page, "c").click(modifiers=["Shift"])
    panel.get_by_role("button", name="Répartir verticalement").click()
    # a at 100..122 and c at 300..322 stay, b goes where the gaps are equal: 189 to 211
    _wait_rect(page, "b", 1, 200)
    rects = _fields(page)
    assert _near(rects["a"], [100, 100, 200, 122]) and _near(rects["c"], [120, 300, 180, 322])
    assert rects["b"][1] - rects["a"][3] == rects["c"][1] - rects["b"][3] or \
        abs((rects["b"][1] - rects["a"][3]) - (rects["c"][1] - rects["b"][3])) < 0.6, rects
    # one step for the three fields
    _undo(page)
    _wait_rect(page, "b", 1, 150)


def test_on_a_turned_page_copies_and_alignment_follow_the_screen(page, ui):
    _open(page, ui, _pdf({"a": [100, 100, 200, 122], "b": [300, 160, 380, 182]}, rotation=90))
    _box(page, "a").click()
    _box(page, "b").click(modifiers=["Shift"])
    # measured once the panel of the selection is drawn (it moves the page sideways)
    a0 = _settled(page, "a")
    b0 = _settled(page, "b")
    # shown upright: a page turned by 90 degrees shows the frames taller than wide
    assert a0["height"] > a0["width"] and b0["x"] < a0["x"] - 20, (a0, b0)
    page.locator(PROPS).get_by_role("button", name="Aligner à gauche").click()
    # b's left on screen is the y0 of its rectangle: the engine writes y0 = 100, as a
    _wait_rect(page, "b", 1, 100)
    assert _near(_fields(page)["b"], [300, 100, 380, 122])
    b1 = _settled(page, "b")
    a1 = _settled(page, "a")
    assert abs(b1["x"] - a1["x"]) < 1.5 and abs(b1["y"] - b0["y"] - (a1["y"] - a0["y"])) < 1.5, (a0, b0, a1, b1)
    _undo(page)
    _box(page, "a").click()
    # « Vers le bas » is down on the screen
    panel = page.locator(PROPS)
    panel.get_by_label("Nombre de copies", exact=True).fill("1")
    panel.get_by_role("button", name="Créer les copies").click()
    _wait_fields(page, 3)
    page.wait_for_timeout(300)
    (copy,) = [n for n in _fields(page) if n not in ("a", "b")]
    c = _settled(page, copy)
    a1 = _settled(page, "a")
    assert abs(c["x"] - a1["x"]) < 1.5 and abs(c["y"] - (a1["y"] + a1["height"])) < 1.5, (a1, c)
    _undo(page)
    _wait_fields(page, 2)
    # Ctrl+drag to the right of the screen: the outline and the copy go right
    _box(page, "a").click()
    a1 = _settled(page, "a")
    x, y = _centre(page, "a")
    page.keyboard.down("Control")
    page.mouse.move(x, y)
    page.mouse.down()
    for i in range(1, 5):
        page.mouse.move(x + i * 15, y)
    g = page.locator(".e30-ghost").bounding_box()
    assert abs(g["x"] - (a1["x"] + 60)) < 2 and abs(g["y"] - a1["y"]) < 2, (a1, g)
    page.mouse.up()
    page.keyboard.up("Control")
    _wait_fields(page, 3)
    (copy,) = [n for n in _fields(page) if n not in ("a", "b")]
    c = _settled(page, copy)
    assert abs(c["x"] - (a1["x"] + 60)) < 2 and abs(c["y"] - a1["y"]) < 2, (a1, c)


# ---- B03: what points 11 to 14 promise, read on the page and by the routes ------------------

def _all(page):
    return page.evaluate("Editor.api('/api/formprep/fields')")["fields"]


def _filled(page):
    return {f["name"]: f.get("value") for f in page.evaluate("Editor.api('/api/overlay/fields')")["fields"]}


def _ctrl_drag(page, name, dx, dy):
    """Ctrl+glisser from the centre of `name` by (dx, dy) points, in steps."""
    s = _scale(page)
    x, y = _centre(page, name)
    page.keyboard.down("Control")
    page.mouse.move(x, y)
    page.mouse.down()
    for i in range(1, 7):
        page.mouse.move(x + i * dx * s / 6, y + i * dy * s / 6)
    page.mouse.up()
    page.keyboard.up("Control")


def test_a_copy_takes_a_free_name_and_the_default_value_never_the_value_filled(page, ui):
    _open(page, ui, _pdf({"a": [100, 100, 200, 122]}))
    _box(page, "a").click()
    default = page.locator(PROPS).get_by_label("Valeur par défaut", exact=True)
    default.fill("défaut")
    default.press("Enter")
    _until(page, "Editor.api('/api/formprep/fields').then(d => d.fields[0].props.default === 'défaut')")
    # the user fills « a » in « Remplir », then comes back
    page.locator(MODE).get_by_role("button", name="Remplir", exact=True).click()
    control = page.locator("#panel-form .e03-form").get_by_label("a", exact=True)
    # The list of « Remplir » is read again after the default value written in « Préparer »:
    # text typed while that redraw is under way could land in the control it replaces (seen
    # twice on a loaded machine). The redrawn list shows the default value as the value of « a ».
    expect(control).to_have_value("défaut")
    control.fill("rempli")
    control.press("Enter")
    _until(page, "Editor.api('/api/overlay/fields').then(d => d.fields.some(f => f.name === 'a' && f.value === 'rempli'))")
    page.locator(MODE).get_by_role("button", name="Préparer", exact=True).click()
    _box(page, "a").click()
    _ctrl_drag(page, "a", 0, 60)
    _wait_fields(page, 2)
    (copy,) = [f for f in _all(page) if f["name"] != "a"]
    assert copy["name"] == "Texte1", copy
    assert copy["props"]["default"] == "défaut", copy
    expect(_box(page, "Texte1")).to_have_count(1)
    filled = _filled(page)
    assert (filled["a"], filled["Texte1"]) == ("rempli", "défaut"), filled
    # « Créer des copies » of the copy: named at the end of the sequence, each with the default
    _box(page, "Texte1").click()
    panel = page.locator(PROPS)
    panel.get_by_label("Nombre de copies", exact=True).fill("3")
    panel.get_by_role("button", name="Créer les copies").click()
    _wait_fields(page, 5)
    names = [f["name"] for f in sorted(_all(page), key=lambda f: f["rect"][1])]
    assert names == ["a", "Texte1", "Texte2", "Texte3", "Texte4"], names
    filled = _filled(page)
    assert [filled[n] for n in names] == ["rempli", "défaut", "défaut", "défaut", "défaut"], filled


def test_the_copy_of_a_radio_button_joins_its_group_with_a_free_export_value(page, ui):
    from fixtures import e29_pdfs
    ui.open_bytes(page, "radio.pdf", e29_pdfs.other_software_form())
    ui.wait_open(page, "radio.pdf", 3)
    ui.open_task(page, "Formulaire")
    page.locator(MODE).get_by_role("button", name="Préparer", exact=True).click()
    page.wait_for_function("document.querySelectorAll('.e29-field').length > 0")
    radios = [f for f in _all(page) if f["kind"] == "radio"]
    if sorted(f["props"]["export"] for f in radios) != ["Autre", "M", "Mme"]:
        raise RuntimeError(f"precondition: the group civilite of three radio buttons, read {radios}")
    first = page.locator('.e29-field[data-name="civilite"]').first
    first.click()
    b = first.bounding_box()
    s = _scale(page)
    x, y = b["x"] + b["width"] / 2, b["y"] + b["height"] / 2
    page.keyboard.down("Control")
    page.mouse.move(x, y)
    page.mouse.down()
    for i in range(1, 7):
        page.mouse.move(x + i * 30 * s, y)
    page.mouse.up()
    page.keyboard.up("Control")
    _until(page, "Editor.api('/api/formprep/fields').then(d => d.fields.filter(f => f.kind === 'radio').length === 4)")
    radios = [f for f in _all(page) if f["kind"] == "radio"]
    assert {(f["name"], f["group"]) for f in radios} == {("civilite", "civilite")}, radios
    exports = sorted(f["props"]["export"] for f in radios)
    assert exports == ["Autre", "Choix1", "M", "Mme"], exports
    (copy,) = [f for f in radios if f["props"]["export"] == "Choix1"]
    assert _near(copy["rect"], [252, 258, 266, 272], 1), copy
    expect(page.locator('.e29-field[data-name="civilite"]')).to_have_count(4)


def test_a_block_stops_at_the_edge_and_ctrl_drag_copies_a_selection(page, ui):
    _open(page, ui, _pdf({"a": [100, 100, 200, 122], "b": [130, 160, 230, 182], "c": [400, 600, 480, 622]}))
    _box(page, "a").click()
    _box(page, "b").click(modifiers=["Shift"])
    # dragged 300 points left: the block stops when « a » meets the left edge, b keeps its place in it
    s = _scale(page)
    x, y = _centre(page, "b")
    page.mouse.move(x, y)
    page.mouse.down()
    for i in range(1, 11):
        page.mouse.move(x - i * 30 * s, y)
    page.mouse.up()
    _wait_rect(page, "a", 0, 0)
    rects = _fields(page)
    assert _near(rects["a"], [0, 100, 100, 122]) and _near(rects["b"], [30, 160, 130, 182]), rects
    assert _near(rects["c"], [400, 600, 480, 622])
    # the same block, Ctrl+glisser 200 points down: each field of the selection copied, in one step
    expect(_selected(page)).to_have_count(2)
    _ctrl_drag(page, "b", 0, 200)
    _wait_fields(page, 5)
    rects = _fields(page)
    copies = sorted((r for n, r in rects.items() if n not in ("a", "b", "c")), key=lambda r: r[1])
    assert _near(copies[0], [0, 300, 100, 322], 1) and _near(copies[1], [30, 360, 130, 382], 1), copies
    assert _near(rects["a"], [0, 100, 100, 122]) and _near(rects["b"], [30, 160, 130, 182]), rects
    page.locator("#btn-undo").click()
    _wait_fields(page, 3)
    # a click on an empty place of the page empties the selection
    _box(page, "a").click()
    _box(page, "b").click(modifiers=["Shift"])
    expect(_selected(page)).to_have_count(2)
    page.mouse.click(*_at(page, 300, 450))
    expect(_selected(page)).to_have_count(0)
    expect(page.locator(PROPS)).not_to_contain_text("champs sélectionnés")
    assert len(_fields(page)) == 3  # the click created nothing

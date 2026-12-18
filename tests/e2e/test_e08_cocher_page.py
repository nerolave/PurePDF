"""Step 08, points 26 and 27 (tool "Cocher") in Chromium: click, preview, move, remove, write, undo.

A click near a drawn box shows the mark centered on it (the server says the box
found); the mark is moved by the mouse or the arrows and removed by its button or
Suppr before writing; "Écrire les marques" writes every mark in one operation, read
back by the API (/api/cocher/drawings) at the expected place; Ctrl+Z removes them.
The page turned by 90 degrees and the page without box are covered.
"""

from __future__ import annotations

import math

import pymupdf
from playwright.sync_api import expect

from fixtures import e02_pdfs as f2
from fixtures import e08_cocher_pdfs as f


def _open(page, rotation=0):
    f2.open_doc(page, f.form_pdf(rotation), "nature.pdf")
    expect(page.locator("#page-image")).to_be_visible()
    page.wait_for_function("document.getElementById('page-image').complete")


def _go(page, n):
    page.get_by_role("button", name=f"Page {n}", exact=True).click()
    page.wait_for_function(f"Editor.state.page === {n - 1}")
    page.wait_for_function("document.getElementById('page-image').complete")


def _shown(rotation, x, y):
    """Unrotated page point -> displayed page point, as PyMuPDF turns the page."""
    doc = pymupdf.open(stream=f.form_pdf(rotation))
    p = pymupdf.Point(x, y) * doc[0].rotation_matrix
    doc.close()
    return p.x, p.y


def _screen(page, rotation, x, y):
    box = page.locator("#page-image").bounding_box()
    info = page.evaluate("Editor.state.doc.pages[Editor.state.page]")
    s = box["width"] / info["width"]
    sx, sy = _shown(rotation, x, y)
    return box["x"] + sx * s, box["y"] + sy * s, s


def _arm(page, *, ui):
    ui.command(page, "Cocher").click()
    expect(page.get_by_role("group", name="Outil Cocher")).to_be_visible()


def _marks(page):
    return page.locator(".e08c-mark")


def _centre_of(locator):
    b = locator.bounding_box()
    return b["x"] + b["width"] / 2, b["y"] + b["height"] / 2


def _drawn(page, n):
    return page.evaluate(f"Editor.api('/api/cocher/drawings/{n}').then(r => r.drawings)")


def _centre(d):
    r = d["rect"]
    return (r[0] + r[2]) / 2, (r[1] + r[3]) / 2


def test_round_boxes_preview_move_remove_write_and_undo(page, ui):
    _open(page)
    _arm(page, ui=ui)
    boxes = f.BOXES[0]
    for _kind, (cx, cy), side in boxes:
        x, y, s = _screen(page, 0, cx + side / 2 + 3, cy - 2)   # a little beside the box
        page.mouse.click(x, y)
        expect(page.locator("#messages")).to_contain_text("Rond trouvé")
    expect(_marks(page)).to_have_count(3)
    for i, (_kind, (cx, cy), _side) in enumerate(boxes):
        mx, my = _centre_of(_marks(page).nth(i))
        x, y, s = _screen(page, 0, cx, cy)
        assert abs(mx - x) <= 1.5 * s and abs(my - y) <= 1.5 * s
    # remove the first by its button, move the second by 20 page points to the right
    _marks(page).nth(0).get_by_role("button", name="Retirer la marque").click()
    expect(_marks(page)).to_have_count(2)
    mark = _marks(page).nth(0)
    mx, my = _centre_of(mark)
    s = _screen(page, 0, 0, 0)[2]
    page.mouse.move(mx, my)
    page.mouse.down()
    page.mouse.move(mx + 10 * s, my, steps=3)
    page.mouse.move(mx + 20 * s, my, steps=3)
    page.mouse.up()
    expect(page.get_by_role("group", name="Outil Cocher")).to_contain_text("2 marques")
    rev = page.evaluate("Editor.state.doc.revision")
    page.get_by_role("button", name="Écrire les marques").click()
    expect(page.locator("#messages")).to_contain_text("2 marques écrites")
    expect(_marks(page)).to_have_count(0)
    page.wait_for_function(f"Editor.state.doc.revision !== {rev}")
    dots = [d for d in _drawn(page, 0) if d["type"] == "f"]
    assert len(dots) == 2
    centres = sorted(_centre(d) for d in dots)
    (c1, y1), (c2, y2) = centres
    assert abs(c1 - (boxes[1][1][0] + 20)) <= 1.5 and abs(y1 - 200) <= 1.5
    assert abs(c2 - boxes[2][1][0]) <= 1 and abs(y2 - 200) <= 1
    annots = page.evaluate("Editor.api('/api/overlay/fields').then(r => r.fields.length)")
    assert annots == 0
    assert page.evaluate("Editor.state.doc.undo_label") == "Cochage de 2 cases"
    page.locator("#viewer").click(position={"x": 5, "y": 5})
    page.keyboard.press("Control+z")
    page.wait_for_function("!Editor.state.doc.can_undo")
    assert [d for d in _drawn(page, 0) if d["type"] == "f"] == []


def test_square_boxes_on_a_rotated_page_get_the_chosen_cross(page, ui):
    _open(page, rotation=90)
    _go(page, 2)
    _arm(page, ui=ui)
    page.get_by_label("Marque dans un carré").select_option("croix")
    kind, (cx, cy), side = f.BOXES[1][1]
    x, y, s = _screen(page, 90, cx - 2, cy + side / 2 + 4)
    page.mouse.click(x, y)
    expect(page.locator("#messages")).to_contain_text("Carré trouvé")
    expect(_marks(page)).to_have_count(1)
    expect(_marks(page).first).to_have_attribute("aria-label", "Marque à écrire\u00a0: croix dans un carré")
    mx, my = _centre_of(_marks(page).first)
    ex, ey, _s = _screen(page, 90, cx, cy)
    assert abs(mx - ex) <= 1.5 * s and abs(my - ey) <= 1.5 * s
    page.get_by_role("button", name="Écrire les marques").click()
    expect(page.locator("#messages")).to_contain_text("1 marque écrite")
    page.wait_for_function("Editor.state.doc.can_undo")
    strokes = [d for d in _drawn(page, 1) if d["type"] == "s" and d["kind"] is None]
    assert strokes, _drawn(page, 1)
    for d in strokes:
        dx, dy = _centre(d)
        assert math.hypot(dx - cx, dy - cy) <= 1


def test_a_page_without_box_sets_the_mark_at_the_click_and_keys_remove_or_close(page, ui):
    _open(page)
    _go(page, 3)
    _arm(page, ui=ui)
    x, y, s = _screen(page, 0, 300, 400)
    page.mouse.click(x, y)
    expect(page.locator("#messages")).to_contain_text("Aucune case dessinée près du clic")
    expect(_marks(page)).to_have_count(1)
    mx, my = _centre_of(_marks(page).first)
    assert abs(mx - x) <= 1.5 * s and abs(my - y) <= 1.5 * s
    # arrows move by 1 point, Suppr removes the focused mark
    _marks(page).first.focus()
    page.keyboard.press("ArrowRight")
    mx2, _ = _centre_of(_marks(page).first)
    assert abs(mx2 - mx - s) <= 0.5
    page.keyboard.press("Delete")
    expect(_marks(page)).to_have_count(0)
    # Escape closes the tool and drops a pending mark; nothing is written
    page.mouse.click(x, y)
    expect(_marks(page)).to_have_count(1)
    page.keyboard.press("Escape")
    expect(_marks(page)).to_have_count(0)
    expect(page.get_by_role("group", name="Outil Cocher")).to_have_count(0)
    assert not page.evaluate("Editor.state.doc.can_undo")
    # disarmed: a click sets nothing
    page.mouse.click(x, y)
    page.wait_for_timeout(300)
    expect(_marks(page)).to_have_count(0)

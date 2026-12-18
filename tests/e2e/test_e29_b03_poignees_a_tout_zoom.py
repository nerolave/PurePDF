"""Step 29, B03, the category (recette 29, point 9): at every zoom and every size a field may have
(6 points of side at least), the inside of the field chosen keeps a zone that moves it, and each of
its eight handles stays reachable.

A Case à cocher is posed by a click (14 x 14 points), made 6 x 6 by its south east handle when the
case asks it, then the zoom is set by the buttons of the zoom pill. The point under the centre of
the field is the field itself, never a handle; the point under the centre of each handle is that
handle; a drag from the centre moves the field and keeps its size.
"""

from __future__ import annotations

import json

import pytest
from playwright.sync_api import expect

from fixtures import e29_pdfs

MODE = '[role=group][aria-label="Partie du formulaire"]'
TYPES = '[role=toolbar][aria-label="Types de champ"]'
BOX = '#formprep-layer .e29-field[data-name="Case1"]'
HANDLES = ["nw", "n", "ne", "e", "se", "s", "sw", "w"]


def _rect(page):
    return page.evaluate("Editor.api('/api/formprep/fields')")["fields"][0]["rect"]


def _wait_rect_changed(page, before):
    page.wait_for_function("(r) => Editor.api('/api/formprep/fields').then(d => JSON.stringify(d.fields[0].rect) !== r)",
                           arg=json.dumps(before))


def _drag(page, x, y, dx, dy):
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x + dx, y + dy, steps=6)
    page.mouse.up()


def _zoom_to(page, target):
    for _ in range(12):
        zoom = page.evaluate("Editor.state.zoom")
        if abs(zoom - target) < 1e-6:
            return
        page.locator("#btn-zoom-in" if zoom < target else "#btn-zoom-out").click()
        page.wait_for_function("(z) => Editor.state.zoom !== z", arg=zoom)
    raise RuntimeError(f"precondition: the zoom {target} is reached by the buttons")


def _settled(page):
    # the layer is redrawn after a zoom, once for the zoom and once for the new image: wait until
    # the chosen field stays the same element for 300 ms, so the handles read are the ones shown
    page.wait_for_function("() => new Promise((done) => { const b = document.querySelector('.e29-field.e29-sel');"
                           " setTimeout(() => done(!!b && b.isConnected"
                           " && document.querySelector('.e29-field.e29-sel') === b), 300); })")


def _under(page, x, y):
    return page.evaluate("([x, y]) => { const e = document.elementFromPoint(x, y);"
                         " return e ? (e.classList.contains('e29-h') ? 'h:' + e.dataset.h"
                         " : e.closest('.e29-field') ? 'field:' + e.closest('.e29-field').dataset.name : e.tagName) : null; }",
                         [x, y])


@pytest.mark.parametrize("side", [6, 14])
@pytest.mark.parametrize("zoom", [0.25, 1, 4])
def test_the_inside_moves_and_every_handle_is_reached_at_every_zoom(page, ui, zoom, side):
    ui.open_bytes(page, "case.pdf", e29_pdfs.no_field_pdf())
    ui.wait_open(page, "case.pdf", 1)
    ui.open_task(page, "Formulaire")
    page.locator(MODE).get_by_role("button", name="Préparer", exact=True).click()
    if abs(page.evaluate("Editor.state.zoom") - 1) > 1e-6:
        raise RuntimeError("precondition: the zoom of the opening is 100 %")
    width = page.evaluate("Editor.state.doc.pages[0].width")
    img = page.locator("#page-image").bounding_box()
    s = img["width"] / width
    page.locator(TYPES).get_by_role("button", name="Case à cocher", exact=True).click()
    page.mouse.click(img["x"] + 200 * s, img["y"] + 200 * s)
    page.wait_for_function("Editor.api('/api/formprep/fields').then(d => d.fields.length === 1)")
    box = page.locator(BOX)
    expect(box).to_have_class("e29-field e29-sel")
    if side == 6:
        before = _rect(page)
        hb = box.locator('.e29-h[data-h="se"]').bounding_box()
        _drag(page, hb["x"] + hb["width"] / 2, hb["y"] + hb["height"] / 2, -8 * s, -8 * s)
        _wait_rect_changed(page, before)
    r = _rect(page)
    if [round(r[2] - r[0]), round(r[3] - r[1])] != [side, side]:
        raise RuntimeError(f"precondition: a field of {side} x {side} points, read {r}")

    _zoom_to(page, zoom)
    expect(box).to_have_class("e29-field e29-sel")
    _settled(page)
    box.scroll_into_view_if_needed()
    page.wait_for_timeout(200)
    b = box.bounding_box()
    cx, cy = b["x"] + b["width"] / 2, b["y"] + b["height"] / 2
    faults = []
    under = _under(page, cx, cy)
    if under != "field:Case1":
        faults.append(f"the centre of the field is {under}, not the field")
    for h in HANDLES:
        hb = box.locator(f'.e29-h[data-h="{h}"]').bounding_box()
        got = _under(page, hb["x"] + hb["width"] / 2, hb["y"] + hb["height"] / 2)
        if got != "h:" + h:
            faults.append(f"the handle {h} is covered by {got}")

    before = _rect(page)
    _drag(page, cx, cy, 30, 20)
    _wait_rect_changed(page, before)
    after = _rect(page)
    if [round(after[2] - after[0], 1), round(after[3] - after[1], 1)] != [side, side]:
        faults.append(f"the drag from the centre resized the field: {before} -> {after}")
    sz = page.locator("#page-image").bounding_box()["width"] / width
    moved = (after[0] - before[0], after[1] - before[1])
    if abs(moved[0] - 30 / sz) > 1.5 or abs(moved[1] - 20 / sz) > 1.5:
        faults.append(f"the drag of 30 x 20 pixels moved the field by {moved} points at the scale {sz}")
    assert not faults, faults

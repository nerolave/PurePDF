"""Step 25, ergonomics pass of tour 1: at 800 px the pill of « Cocher » still covers the top of the page.

Defect: B70 (23/B49) is fixed at 1024 px, where the shorter labels keep the pill on one row. In
a narrower window that the application accepts (800 x 700, the side panel open by default;
app/window.py min_size is 640 x 480), the pill still goes on two rows (78 px, from 60 to 138)
while the top of the first page at 100 % stays at 114: the pill covers its first 24 px, and a box
drawn 12 points from the top of the page lies under it, out of reach of a click.

Expected (recipe 25, rule 1: under a width where the pill would take two rows, it keeps one; and
the rule of step 09, the page does not jump): with the page opened at 100 % and nothing else
done, a box at the very top of the page is not under the pill of « Cocher » at 800 px.
"""

from __future__ import annotations

import pymupdf
import pytest
from playwright.sync_api import expect

BOX = ((150.0, 12.0), 10.0)  # center and side, in points, 7 to 17 points from the top


class Precondition(Exception):
    """A step before the assertion failed: not the reported defect."""


def _very_top_box_pdf() -> bytes:
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    (cx, cy), side = BOX
    page.draw_rect(pymupdf.Rect(cx - side / 2, cy - side / 2, cx + side / 2, cy + side / 2),
                   color=(0, 0, 0), width=0.8)
    page.insert_text((cx + side / 2 + 6, cy + 4), "Case du haut", fontsize=9, fontname="helv")
    page.insert_text((72, 200), "Corps du formulaire.", fontsize=11, fontname="helv")
    data = doc.tobytes()
    doc.close()
    return data


def test_a_box_at_the_very_top_is_not_under_the_pill_at_800(page, ui):
    page.set_viewport_size({"width": 800, "height": 700})
    ui.open_bytes(page, "tout-en-haut.pdf", _very_top_box_pdf())
    ui.wait_open(page, "tout-en-haut.pdf", 1)
    page.wait_for_function("document.getElementById('page-image').complete")
    if page.evaluate("Editor.state.zoom") != 1:
        raise Precondition("the page is not shown at 100 %")
    if page.evaluate("document.getElementById('viewer').scrollTop") != 0:
        raise Precondition("the viewer is scrolled before the tool is chosen")
    ui.command(page, "Cocher").click()
    try:
        expect(page.get_by_role("group", name="Outil Cocher")).to_be_visible()
    except AssertionError as exc:
        raise Precondition(f"the pill of Cocher does not show: {exc}") from None
    page.wait_for_timeout(300)

    box = page.locator("#page-image").bounding_box()
    (cx, cy), _side = BOX
    s = box["width"] / 595
    x, y = box["x"] + cx * s, box["y"] + cy * s
    if not (0 <= x <= 800 and 0 <= y <= 700):
        raise Precondition(f"the box is out of the window ({x:.0f}, {y:.0f})")
    pill = page.locator("#tool-pill").bounding_box()
    covered = page.evaluate("([x, y]) => !!document.elementFromPoint(x, y).closest('#tool-pill')", [x, y])
    assert not covered, (
        f"at 800 px the box 12 pt from the top of the page ({x:.0f}, {y:.0f}) lies under the pill of "
        f"Cocher (pill {pill['y']:.0f} to {pill['y'] + pill['height']:.0f}, top of the page {box['y']:.0f})")


# The last step of the rule (tour 2): under about 780 px, panel open, the pill of Cocher wraps its
# commands inside itself; the page area keeps the room of the wrapped pill above the page before
# the tool is chosen, so the box at the top of the page is still free and the page did not jump.
@pytest.mark.parametrize("width", [760, 700, 640])
def test_the_wrapped_pill_covers_no_top_of_the_page(page, ui, width):
    page.set_viewport_size({"width": width, "height": 700})
    ui.open_bytes(page, "tout-en-haut.pdf", _very_top_box_pdf())
    ui.wait_open(page, "tout-en-haut.pdf", 1)
    page.wait_for_function("document.getElementById('page-image').complete")
    if page.evaluate("Editor.state.zoom") != 1:
        raise Precondition("the page is not shown at 100 %")
    before = page.locator("#page-image").bounding_box()
    ui.command(page, "Cocher").click()
    try:
        expect(page.get_by_role("group", name="Outil Cocher")).to_be_visible()
    except AssertionError as exc:
        raise Precondition(f"the pill of Cocher does not show: {exc}") from None
    page.wait_for_timeout(300)
    after = page.locator("#page-image").bounding_box()
    pill = page.evaluate("""() => { const b = document.getElementById('tool-pill'), p = b.getBoundingClientRect();
      return {cls: b.className, bottom: p.bottom, outside: Array.from(b.querySelectorAll('button, select')).filter((c) => {
        const r = c.getBoundingClientRect();
        return r.left < p.left - 0.5 || r.right > p.right + 0.5 || r.top < p.top - 0.5 || r.bottom > p.bottom + 0.5; })
        .map((c) => c.textContent.trim())}; }""")
    assert abs(after["y"] - before["y"]) < 1, f"the page jumped from {before['y']} to {after['y']}"
    assert not pill["outside"], f"at {width} px commands lie out of the pill: {pill}"
    assert pill["bottom"] <= after["y"], f"at {width} px the pill ({pill}) covers the top of the page ({after['y']})"

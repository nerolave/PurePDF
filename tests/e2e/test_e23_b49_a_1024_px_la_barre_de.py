"""Step 23, ergonomics pass of tour 1: at 1024 px the pill of « Cocher » goes on two rows and
still covers the top of the first page at 100 %.

The fix of RT2 (B21 of step 23) keeps a room of 66 px above the first page, the height of a
pill on one row. At 1024 x 700 the pill of « Cocher » holds its commands on a second row
(class ``two``, 78 px high): when the tool is chosen, the viewer pads itself and scrolls by the
same amount so that the page does not move, and the pill then covers the first 24 px of the page
(measured: pill 60 to 138, top of the page at 114). A box drawn 12 points from the top of the
page lies under the pill: a click on it lands on the pill, and the box can only be ticked after
the user guesses that a scroll up brings it out.

Expected (recipe 23, point 12, RT2): with the page opened at 100 % and nothing else done, a box
at the very top of the page is not under the pill of « Cocher », and a click on it with
« Cocher » finds it, at 1024 px as at 1440 px.
"""

from __future__ import annotations

import pymupdf
from playwright.sync_api import expect

from bandeaux import close_banners

BOX = ((300.0, 12.0), 10.0)  # center and side, in points, 7 to 17 points from the top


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


def test_a_box_at_the_very_top_is_ticked_with_cocher_at_1024(page, ui):
    page.set_viewport_size({"width": 1024, "height": 700})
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
    close_banners(page)  # « Document ouvert » lies on the box for five seconds (step 85)
    page.wait_for_timeout(300)

    box = page.locator("#page-image").bounding_box()
    (cx, cy), _side = BOX
    s = box["width"] / 595
    x, y = box["x"] + cx * s, box["y"] + cy * s
    pill = page.locator("#tool-pill").bounding_box()
    covered = page.evaluate("([x, y]) => !!document.elementFromPoint(x, y).closest('#tool-pill')", [x, y])
    assert not covered, (
        f"the box 12 pt from the top of the page ({x:.0f}, {y:.0f}) lies under the pill of Cocher "
        f"(pill {pill['y']:.0f} to {pill['y'] + pill['height']:.0f}, top of the page {box['y']:.0f})")
    page.mouse.click(x, y)
    expect(page.locator("#messages")).to_contain_text("Carré trouvé")

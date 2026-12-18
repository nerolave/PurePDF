"""Step 36, B02: Ctrl and the wheel on a page of a row keep the point of that page under the mouse.

finition.js found the page under the mouse by its height only (slotUnder): in a row, that was the
first page of the row, so Ctrl and the wheel over a page on the right kept the point of the page
on the left under the mouse, and the page pointed at jumped away. Wanted: the page under the
mouse (abscissa and ordinate), the point under the mouse kept as far as the scroll allows (here
the height: at these zooms the rows hold in the width, without a horizontal bar).
"""

from __future__ import annotations

from playwright.sync_api import expect

from test_e36_deux_pages import a4_pdf, check_rows, open_doc, settle, slot_box


def ctrl_wheel(page, x, y, dy):
    page.mouse.move(x, y)
    page.keyboard.down("Control")
    page.mouse.wheel(0, dy)
    page.keyboard.up("Control")


def test_ctrl_wheel_over_the_page_on_the_right_keeps_its_point_under_the_mouse(page, ui):
    open_doc(page, ui, a4_pdf(9), "neuf.pdf", 9)
    while page.locator("#zoom-factor").inner_text() != "50 %":
        page.get_by_role("button", name="Zoom arrière").click()
    settle(page)
    rows = check_rows(page)
    assert [s["page"] for s in rows[0]] == [0, 1, 2, 3], rows
    box = slot_box(page, 3)
    fx, fy = 0.5, 0.4
    x, y = box["x"] + box["width"] * fx, box["y"] + box["height"] * fy
    ctrl_wheel(page, x, y, -100)
    expect(page.locator("#zoom-factor")).to_have_text("75 %")
    settle(page)
    rows = check_rows(page)
    assert all(3 not in [s["page"] for s in r] for r in rows[:1]), rows   # page 4 left the first row
    now = slot_box(page, 3)
    assert abs(now["y"] + now["height"] * fy - y) <= 3, (now, y)

"""Step 08, points 1, 2 and 15 bis in the real pywebview window (WebView2), driven by CDP.

Skipped unless EDITOR_TEST_REAL_WINDOW=1: it opens a real window on the desktop.
Every gesture is an input event of CDP (page.mouse, page.keyboard), never a
dispatchEvent: pywebview injects webview/js/customize.js in the window, whose
dragstart listener cancelled the native drag of a thumbnail grabbed by its image.
The order is read on the pages (their text, written apart by the extract route).
"""

from __future__ import annotations

import os
import time

import pytest
from playwright.sync_api import expect

from fixtures import e08_pdfs as f
from fixtures.e08_fenetre import real_window

pytestmark = pytest.mark.skipif(os.environ.get("EDITOR_TEST_REAL_WINDOW") != "1",
                                reason="set EDITOR_TEST_REAL_WINDOW=1 to drive the real window")


def _pdf(tmp_path, count=5):
    path = tmp_path / "lettres.pdf"
    path.write_bytes(f.named_pages_pdf(count))
    return path


def _wait_thumbs(page):
    page.wait_for_function("""Array.from(document.querySelectorAll('.thumb img'))
                              .every(i => i.complete && i.naturalHeight > 0)""")


def _thumb(page, n):
    return page.get_by_role("button", name=f"Page {n}", exact=True)


def _centre(box, where=0.5):
    return box["x"] + box["width"] / 2, box["y"] + box["height"] * where


def _mouse_drag(page, start, end, steps=10):
    page.mouse.move(*start)
    page.mouse.down()
    for i in range(1, steps + 1):
        page.mouse.move(start[0] + (end[0] - start[0]) * i / steps,
                        start[1] + (end[1] - start[1]) * i / steps)
        time.sleep(0.03)
    page.mouse.up()


def test_a_thumbnail_grabbed_by_its_image_moves_in_the_real_window(browser, tmp_path):
    with real_window(_pdf(tmp_path), tmp_path, browser.browser_type, ready_pages=5) as page:
        _wait_thumbs(page)
        assert page.evaluate("!!(window.pywebview && window.pywebview.api)")
        start = _centre(_thumb(page, 1).locator("img").bounding_box())
        end = _centre(_thumb(page, 4).bounding_box(), 0.1)
        _mouse_drag(page, start, end)
        page.wait_for_function("Editor.state.doc.can_undo", timeout=10000)
        expect(page.locator(".message.success").filter(has_text="1 page déplacée en position 3").last).to_be_visible()
        assert f.order_by_api(page, tmp_path / "out") == ["B", "C", "A", "D", "E"]
        assert page.evaluate("[Editor.state.page, Editor.state.selection]") == [2, [2]]


def test_two_thumbnails_selected_by_ctrl_click_move_together_in_the_real_window(browser, tmp_path):
    with real_window(_pdf(tmp_path), tmp_path, browser.browser_type, ready_pages=5) as page:
        _wait_thumbs(page)
        page.mouse.click(*_centre(_thumb(page, 2).locator("img").bounding_box()))
        page.keyboard.down("Control")
        page.mouse.click(*_centre(_thumb(page, 4).locator("img").bounding_box()))
        page.keyboard.up("Control")
        assert page.evaluate("Editor.state.selection") == [1, 3]
        # the window is about 820 px high: the last thumbnail is below the column until scrolled
        _thumb(page, 5).scroll_into_view_if_needed()
        start =_centre(_thumb(page, 4).locator("img").bounding_box())
        end = _centre(_thumb(page, 5).bounding_box(), 0.9)
        _mouse_drag(page, start, end)
        page.wait_for_function("Editor.state.doc.can_undo", timeout=10000)
        assert f.order_by_api(page, tmp_path / "out") == ["A", "C", "E", "B", "D"]
        page.keyboard.press("Control+z")
        page.wait_for_function("!Editor.state.doc.can_undo")
        assert f.order_by_api(page, tmp_path / "out") == list("ABCDE")


def test_ctrl_wheel_zooms_one_step_in_the_real_window(browser, tmp_path):
    with real_window(_pdf(tmp_path, 2), tmp_path, browser.browser_type, ready_pages=2) as page:
        expect(page.locator("#page-image")).to_be_visible()
        ratio = page.evaluate("devicePixelRatio")
        expect(page.locator("#zoom-factor")).to_have_text("100 %")
        box = page.locator("#page-image").bounding_box()
        page.mouse.move(*_centre(box, 0.3))
        page.keyboard.down("Control")
        page.mouse.wheel(0, -100)
        page.keyboard.up("Control")
        expect(page.locator("#zoom-factor")).to_have_text("125 %")
        page.keyboard.down("Control")
        page.mouse.wheel(0, 100)
        page.mouse.wheel(0, 100)
        page.keyboard.up("Control")
        expect(page.locator("#zoom-factor")).to_have_text("75 %")
        assert page.evaluate("devicePixelRatio") == ratio

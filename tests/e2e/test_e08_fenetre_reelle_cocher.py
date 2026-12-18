"""Step 08, point 27 for the tool "Cocher" (point 26) in the real pywebview window (WebView2).

Skipped unless EDITOR_TEST_REAL_WINDOW=1: it opens a real window on the desktop.
Every gesture is an input event of CDP (page.mouse, page.keyboard), never a
dispatchEvent: the tool is armed, two round boxes are clicked, the mark of the
second is removed by Suppr, the first is written by the button; the dot is read
back by the API (/api/cocher/drawings) centered on its box, and Ctrl+Z removes it.
"""

from __future__ import annotations

import os

import pytest
from playwright.sync_api import expect

from fixtures import e08_cocher_pdfs as f
from fixtures.e08_fenetre import real_window

pytestmark = pytest.mark.skipif(os.environ.get("EDITOR_TEST_REAL_WINDOW") != "1",
                                reason="set EDITOR_TEST_REAL_WINDOW=1 to drive the real window")


def _screen(page, x, y):
    box = page.locator("#page-image").bounding_box()
    width = page.evaluate("Editor.state.doc.pages[Editor.state.page].width")
    s = box["width"] / width
    return box["x"] + x * s, box["y"] + y * s


def _dots(page):
    drawn = page.evaluate("Editor.api('/api/cocher/drawings/0').then(r => r.drawings)")
    return [((d["rect"][0] + d["rect"][2]) / 2, (d["rect"][1] + d["rect"][3]) / 2)
            for d in drawn if d["type"] == "f"]


def test_a_round_box_is_ticked_by_the_mouse_in_the_real_window(browser, tmp_path, ui):
    pdf = tmp_path / "nature.pdf"
    pdf.write_bytes(f.form_pdf())
    with real_window(pdf, tmp_path, browser.browser_type, ready_pages=3) as page:
        expect(page.locator("#page-image")).to_be_visible()
        page.wait_for_function("document.getElementById('page-image').complete")
        page.locator("#page-image").scroll_into_view_if_needed()
        tool = ui.command(page, "Cocher")
        page.mouse.click(*_centre(tool.bounding_box()))
        expect(page.get_by_role("group", name="Outil Cocher")).to_be_visible()
        (_k1, (x1, y1), side), (_k2, (x3, y3), _s) = f.BOXES[0][0], f.BOXES[0][2]
        page.mouse.click(*_screen(page, x1 + side / 2 + 2, y1 + 1))
        page.mouse.click(*_screen(page, x3 - 1, y3 - side / 2 - 2))
        marks = page.locator(".e08c-mark")
        expect(marks).to_have_count(2)
        page.mouse.click(*_centre(marks.nth(1).bounding_box()))
        page.keyboard.press("Delete")
        expect(marks).to_have_count(1)
        page.mouse.click(*_centre(page.get_by_role("button", name="Écrire les marques").bounding_box()))
        expect(page.locator(".message.success").filter(has_text="1 marque écrite").last).to_be_visible()
        page.wait_for_function("Editor.state.doc.can_undo")
        dots = _dots(page)
        assert len(dots) == 1 and abs(dots[0][0] - x1) <= 1 and abs(dots[0][1] - y1) <= 1, dots
        assert page.evaluate("Editor.api('/api/overlay/fields').then(r => r.fields.length)") == 0
        page.keyboard.press("Escape")   # closes the tool
        expect(page.get_by_role("group", name="Outil Cocher")).to_have_count(0)
        page.keyboard.press("Control+z")
        page.wait_for_function("!Editor.state.doc.can_undo")
        assert _dots(page) == []


def _centre(box):
    return box["x"] + box["width"] / 2, box["y"] + box["height"] / 2

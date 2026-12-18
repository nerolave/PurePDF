"""Step 59, validator t2 (ergonomics), regression of B01: the view « Options » still scrolls in the
part of the window the page really gets when the application opens.

app/window.py opens the window with ``width=1280, height=860``; pywebview (winforms backend) gives
those numbers to ``Form.Size``, the outer size of the window, title bar and frame included. The page
gets the client area only: for a window of the standard style, Windows takes 16 px of width and
39 px of height for the frame (AdjustWindowRectEx), so the page is 1264 x 821. The test of B01 sets
a viewport of 1280 x 860, the outer size, and passes; at 1264 x 821 the link « Réinitialiser les
options » sits under the bottom of the part of the panel that shows the view, and the view scrolls.

Expected (B01, maquette A chosen by the human because everything is visible on one page): every line
of the view and the link visible without scrolling in the window the application opens with.
"""

from __future__ import annotations

import ctypes
import re
import sys
from ctypes import wintypes
from pathlib import Path

import pytest
from playwright.sync_api import expect

from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401 - autouse: never the real folder of the preferences

WINDOW_PY = Path(__file__).resolve().parents[2] / "app" / "window.py"

MEASURE = """() => {
  const link = document.getElementById('e58-reset-all');
  let box = link.parentElement;
  while (box && !/auto|scroll/.test(getComputedStyle(box).overflowY)) box = box.parentElement;
  const shown = box.getBoundingClientRect();
  const hidden = [...document.querySelectorAll('#panel-slot .e59-row, #e58-reset-all')]
    .filter((e) => e.getClientRects().length && e.getBoundingClientRect().bottom > shown.bottom + 0.5)
    .map((e) => (e.querySelector('.e59-name') || e).textContent);
  return {top: box.scrollTop, scroll: box.scrollHeight - box.clientHeight, shownBottom: shown.bottom, hidden};
}"""


def client_area_of_the_opening_window():
    """The client area of a window of the standard style whose outer size is the one of app/window.py."""
    found = re.search(r"width=(\d+),\s*height=(\d+)", WINDOW_PY.read_text(encoding="utf-8"))
    assert found, "app/window.py no longer opens its window with width= and height="
    width, height = int(found.group(1)), int(found.group(2))
    frame = wintypes.RECT(0, 0, 0, 0)
    WS_OVERLAPPEDWINDOW = 0x00CF0000
    assert ctypes.windll.user32.AdjustWindowRectEx(ctypes.byref(frame), WS_OVERLAPPEDWINDOW, False, 0)
    return (width, height), (width - (frame.right - frame.left), height - (frame.bottom - frame.top))


@pytest.mark.skipif(sys.platform != "win32", reason="the frame of a window of Windows")
def test_the_whole_view_shows_without_scrolling_in_the_client_area_of_the_opening_window(page):
    outer, (width, height) = client_area_of_the_opening_window()
    # precondition, read apart: the window opens at 1280 x 860 and its frame takes room from the page
    assert outer == (1280, 860), outer
    assert height < 860 and width < 1280, (width, height)
    page.set_viewport_size({"width": width, "height": height})
    page.get_by_role("navigation", name="Tâches").get_by_role("button", name="Options", exact=True).click()
    view = page.locator("#panel-slot")
    expect(view.get_by_role("heading", name="Gardé sur ce PC")).to_be_attached()
    expect(view.locator("#e58-forget-mentions-state")).not_to_contain_text("lecture")
    got = page.evaluate(MEASURE)
    assert got["top"] == 0, got
    assert got["hidden"] == [] and got["scroll"] == 0, (
        f"in the client area {width} x {height} of the window of 1280 x 860, the view scrolls by "
        f"{got['scroll']} px and these sit under the visible part (bottom {got['shownBottom']}): {got['hidden']}")

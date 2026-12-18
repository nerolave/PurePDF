"""Step 72, point 6 in the real pywebview window: a pinch of Windows zooms the PDF, not the window.

Skipped unless EDITOR_TEST_REAL_WINDOW=1 (model: tests/e2e/test_e71_fenetre_reelle.py). The pinch is
two real contacts of Windows: ``InitializeTouchInjection`` for two, then ``InjectTouchInput`` with
both contacts in each frame, at the pixels of the screen where WebView2 draws the page. It goes
through the input stack of Windows, the window, WebView2 and its own pinch zoom, which no event of
the debugging port goes through. Windows refusing the injection is a failure with its code.
"""

from __future__ import annotations

import ctypes
import os
import time
from ctypes import wintypes

import pytest
from playwright.sync_api import expect

import test_e19_fermeture as W
from test_e22_fenetre_reelle import _area, _locked, _title, _to_front, _windows
from test_e71_fenetre_reelle import (FLAG_DOWN, FLAG_INCONTACT, FLAG_INRANGE, FLAG_UP, FLAG_UPDATE, PT_TOUCH,
                                     POINTER_TOUCH_INFO, TOUCH_FEEDBACK_NONE, TOUCH_MASK_ALL, _physical,
                                     _render_widget, _to_screen, user32)
from test_e72_pincer import sizes

pytestmark = pytest.mark.skipif(os.environ.get("EDITOR_TEST_REAL_WINDOW") != "1",
                                reason="set EDITOR_TEST_REAL_WINDOW=1 to drive the real window")


def _inject(points, flags: int) -> None:
    """One frame of the touch screen: every contact of ``points`` with ``flags``."""
    infos = (POINTER_TOUCH_INFO * len(points))()
    for n, (x, y) in enumerate(points):
        info = infos[n]
        info.pointerInfo.pointerType = PT_TOUCH
        info.pointerInfo.pointerId = n
        info.pointerInfo.pointerFlags = flags
        info.pointerInfo.ptPixelLocation = wintypes.POINT(x, y)
        info.touchMask = TOUCH_MASK_ALL
        info.rcContact = wintypes.RECT(x - 2, y - 2, x + 2, y + 2)
        info.orientation = 90
        info.pressure = 32000
    if not user32.InjectTouchInput(len(points), infos):
        code = ctypes.get_last_error()
        raise AssertionError(f"Windows refused the touch (InjectTouchInput, flags {flags:#x}): error {code}"
                             f" ({ctypes.FormatError(code).strip()})")


def _pinch(centre: tuple[int, int], d0: int, d1: int, steps: int = 15) -> None:
    _physical()
    if not user32.InitializeTouchInjection(2, TOUCH_FEEDBACK_NONE):
        code = ctypes.get_last_error()
        raise AssertionError(f"Windows refused the touch injection (InitializeTouchInjection): error {code}"
                             f" ({ctypes.FormatError(code).strip()})")

    def at(d):
        half = round(d / 2)
        return [(centre[0] - half, centre[1]), (centre[0] + half, centre[1])]

    _inject(at(d0), FLAG_DOWN | FLAG_INRANGE | FLAG_INCONTACT)
    time.sleep(0.05)
    for k in range(1, steps + 1):
        _inject(at(d0 + (d1 - d0) * k / steps), FLAG_UPDATE | FLAG_INRANGE | FLAG_INCONTACT)
        time.sleep(0.03)
    _inject(at(d1), FLAG_UP)
    time.sleep(0.5)


def test_a_pinch_of_windows_zooms_the_pdf_and_the_window_keeps_its_size(browser, tmp_path, ui):
    assert not _locked(), "the session of Windows is locked: no touch reaches a window then"
    pdf = W._pdf(tmp_path, "pincer.pdf")
    with W._window(browser, tmp_path, pdf) as (proc, page):
        main = max(_windows(proc.pid), key=_area)
        assert _to_front(main), (f"the window {_title(main)!r} could not be put in front,"
                                 f" held by {_title(user32.GetForegroundWindow())!r}")
        expect(page.locator("#page-image")).to_be_visible()
        expect(page.locator("#zoom-factor")).to_have_text("100 %")
        before = sizes(page)
        box = page.locator("#viewer").bounding_box()
        cx, cy = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
        widget = _render_widget(main)
        left = _to_screen(widget, page, cx - 50, cy)
        right = _to_screen(widget, page, cx + 50, cy)
        centre = ((left[0] + right[0]) // 2, (left[1] + right[1]) // 2)
        d0 = right[0] - left[0]          # 100 pixels of the page, in pixels of the screen
        assert _to_front(main), "the window left the front before the touch"
        _pinch(centre, d0, 2 * d0)
        page.wait_for_function("Editor.state.zoom > 1.5")
        zoom = page.evaluate("Editor.state.zoom")
        assert 1.5 < zoom < 2.5, zoom
        expect(page.locator("#zoom-factor")).to_have_text(f"{round(zoom * 100)} %")
        assert sizes(page) == before, "WebView2 zoomed the window itself"
        # on the pane of the thumbnails, a pinch zooms nothing at all
        thumbs = page.locator("#thumbnails").bounding_box()
        tx, ty = thumbs["x"] + thumbs["width"] / 2, thumbs["y"] + thumbs["height"] / 2
        a, b = _to_screen(widget, page, tx - 20, ty), _to_screen(widget, page, tx + 20, ty)
        _pinch(((a[0] + b[0]) // 2, a[1]), b[0] - a[0], 4 * (b[0] - a[0]))
        assert page.evaluate("Editor.state.zoom") == zoom
        assert sizes(page) == before, "WebView2 zoomed the window itself"

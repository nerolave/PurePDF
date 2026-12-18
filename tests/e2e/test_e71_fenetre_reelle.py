"""Step 71, point 9 in the real pywebview window: a touch of Windows slides a case of « Texte ».

Skipped unless EDITOR_TEST_REAL_WINDOW=1 (model: tests/e2e/test_e67_fenetre_reelle.py). The case is
laid through the debugging port (as the other tests of the real window do); the slide is a real touch
of Windows: ``InitializeTouchInjection`` then ``InjectTouchInput`` of user32 (Windows 8 and later, no
right of administrator), at the pixels of the screen where WebView2 draws the grip « Déplacer ». It
goes through the input stack of Windows, the window, WebView2 and its decision to scroll or not,
which no event of the debugging port goes through. Windows refusing the injection is a failure
with its code, never a skip.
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

pytestmark = pytest.mark.skipif(os.environ.get("EDITOR_TEST_REAL_WINDOW") != "1",
                                reason="set EDITOR_TEST_REAL_WINDOW=1 to drive the real window")

user32 = ctypes.WinDLL("user32", use_last_error=True)
PT_TOUCH = 2
TOUCH_FEEDBACK_NONE = 3
FLAG_INRANGE, FLAG_INCONTACT = 0x2, 0x4
FLAG_DOWN, FLAG_UPDATE, FLAG_UP = 0x10000, 0x20000, 0x40000
TOUCH_MASK_ALL = 0x7  # contact area, orientation, pressure


class POINTER_INFO(ctypes.Structure):
    _fields_ = [("pointerType", wintypes.DWORD), ("pointerId", ctypes.c_uint32),
                ("frameId", ctypes.c_uint32), ("pointerFlags", ctypes.c_uint32),
                ("sourceDevice", wintypes.HANDLE), ("hwndTarget", wintypes.HWND),
                ("ptPixelLocation", wintypes.POINT), ("ptHimetricLocation", wintypes.POINT),
                ("ptPixelLocationRaw", wintypes.POINT), ("ptHimetricLocationRaw", wintypes.POINT),
                ("dwTime", wintypes.DWORD), ("historyCount", ctypes.c_uint32),
                ("InputData", ctypes.c_int32), ("dwKeyStates", wintypes.DWORD),
                ("PerformanceCount", ctypes.c_uint64), ("ButtonChangeType", ctypes.c_int)]


class POINTER_TOUCH_INFO(ctypes.Structure):
    _fields_ = [("pointerInfo", POINTER_INFO), ("touchFlags", ctypes.c_uint32),
                ("touchMask", ctypes.c_uint32), ("rcContact", wintypes.RECT),
                ("rcContactRaw", wintypes.RECT), ("orientation", ctypes.c_uint32),
                ("pressure", ctypes.c_uint32)]


def _physical() -> None:
    with_context = getattr(user32, "SetThreadDpiAwarenessContext", None)
    if with_context is not None:
        with_context.restype = ctypes.c_void_p
        with_context(ctypes.c_void_p(-4))  # DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2


def _render_widget(main: int) -> int:
    """The child window where WebView2 draws the page and receives the input."""
    found = []
    proto = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def each(hwnd, _):
        name = ctypes.create_unicode_buffer(128)
        user32.GetClassNameW(hwnd, name, 128)
        if name.value == "Chrome_RenderWidgetHostHWND" and user32.IsWindowVisible(hwnd):
            found.append(hwnd)
        return True

    user32.EnumChildWindows(main, proto(each), 0)
    assert found, "no window of WebView2 (Chrome_RenderWidgetHostHWND) in the editor"
    return found[0]


def _to_screen(widget: int, page, x: float, y: float) -> tuple[int, int]:
    """A point of the page (CSS pixels) in the pixels of the screen."""
    _physical()
    origin = wintypes.POINT(0, 0)
    user32.ClientToScreen(widget, ctypes.byref(origin))
    r = wintypes.RECT()
    user32.GetClientRect(widget, ctypes.byref(r))
    scale = (r.right - r.left) / page.evaluate("window.innerWidth")
    return round(origin.x + x * scale), round(origin.y + y * scale)


def _inject(x: int, y: int, flags: int) -> None:
    info = POINTER_TOUCH_INFO()
    info.pointerInfo.pointerType = PT_TOUCH
    info.pointerInfo.pointerId = 0
    info.pointerInfo.pointerFlags = flags
    info.pointerInfo.ptPixelLocation = wintypes.POINT(x, y)
    info.touchMask = TOUCH_MASK_ALL
    info.rcContact = wintypes.RECT(x - 2, y - 2, x + 2, y + 2)
    info.orientation = 90
    info.pressure = 32000
    if not user32.InjectTouchInput(1, ctypes.byref(info)):
        code = ctypes.get_last_error()
        raise AssertionError(f"Windows refused the touch (InjectTouchInput, flags {flags:#x}): error {code}"
                             f" ({ctypes.FormatError(code).strip()})")


def _slide(a: tuple[int, int], b: tuple[int, int], steps: int = 12) -> None:
    _physical()
    if not user32.InitializeTouchInjection(1, TOUCH_FEEDBACK_NONE):
        code = ctypes.get_last_error()
        raise AssertionError(f"Windows refused the touch injection (InitializeTouchInjection): error {code}"
                             f" ({ctypes.FormatError(code).strip()})")
    _inject(*a, FLAG_DOWN | FLAG_INRANGE | FLAG_INCONTACT)
    time.sleep(0.05)
    for k in range(1, steps + 1):
        x = round(a[0] + (b[0] - a[0]) * k / steps)
        y = round(a[1] + (b[1] - a[1]) * k / steps)
        _inject(x, y, FLAG_UPDATE | FLAG_INRANGE | FLAG_INCONTACT)
        time.sleep(0.02)
    _inject(*b, FLAG_UP)
    time.sleep(0.3)


def test_a_touch_of_windows_slides_a_case_of_texte(browser, tmp_path, ui):
    assert not _locked(), "the session of Windows is locked: no touch reaches a window then"
    pdf = W._pdf(tmp_path, "doigt.pdf")
    with W._window(browser, tmp_path, pdf) as (proc, page):
        main = max(_windows(proc.pid), key=_area)
        assert _to_front(main), (f"the window {_title(main)!r} could not be put in front,"
                                 f" held by {_title(user32.GetForegroundWindow())!r}")
        # the case laid as in the other tests of the real window: by the debugging port
        ui.command(page, "Texte").click()
        img = page.locator("#page-image").bounding_box()
        page.mouse.click(img["x"] + img["width"] * 0.25, img["y"] + img["height"] * 0.3)
        area = page.get_by_label("Texte à ajouter")
        expect(area).to_be_visible()
        area.fill("Au doigt de Windows")
        before = area.bounding_box()
        grip = page.locator(".e03-grip").bounding_box()
        widget = _render_widget(main)
        gx, gy = grip["x"] + grip["width"] / 2, grip["y"] + grip["height"] / 2
        a = _to_screen(widget, page, gx, gy)
        b = _to_screen(widget, page, gx + 90, gy + 60)
        assert _to_front(main), "the window left the front before the touch"
        _slide(a, b)
        after = area.bounding_box()
        assert after["x"] > before["x"] + 60 and after["y"] > before["y"] + 40, (
            f"the touch of Windows did not move the case: {before} then {after}")

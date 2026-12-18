"""F11 in the real pywebview window: full screen, back, and kept from one launch to the next.

Skipped unless EDITOR_TEST_REAL_WINDOW=1 (model: tests/e2e/test_e67_fenetre_reelle.py). The key goes to
the page by the debugging connection, as a key pressed in the window; the window must then cover its
whole screen, and come back to its former bounds at the second F11. A window closed full screen opens
full screen at the next launch (keep_window and restore_window of app/window.py, step 67).
"""

from __future__ import annotations

import ctypes
import os
import time
from ctypes import wintypes

import pytest

import test_e19_fermeture as W
from test_e34_onglets import _open
from test_e67_fenetre_reelle import _close, _kept, _main, _physical, _rect

pytestmark = pytest.mark.skipif(os.environ.get("EDITOR_TEST_REAL_WINDOW") != "1",
                                reason="set EDITOR_TEST_REAL_WINDOW=1 to drive the real window")

user32 = ctypes.windll.user32


class _MonitorInfo(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT),
                ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]


def _screen_of(hwnd: int) -> tuple[int, int, int, int]:
    _physical()
    user32.MonitorFromWindow.restype = ctypes.c_void_p
    monitor = user32.MonitorFromWindow(hwnd, 2)  # MONITOR_DEFAULTTONEAREST
    info = _MonitorInfo()
    info.cbSize = ctypes.sizeof(_MonitorInfo)
    assert user32.GetMonitorInfoW(ctypes.c_void_p(monitor), ctypes.byref(info))
    r = info.rcMonitor
    return r.left, r.top, r.right - r.left, r.bottom - r.top


def _until(check, seconds: float = 10.0) -> bool:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if check():
            return True
        time.sleep(0.2)
    return check()


def _press_f11(page) -> None:
    page.wait_for_function("() => !!(window.pywebview && window.pywebview.api"
                           " && window.pywebview.api.toggle_full_screen)", timeout=20000)
    page.keyboard.press("F11")


def test_f11_puts_the_window_full_screen_and_f11_again_gives_it_back(browser, tmp_path, _preferences_file):
    pdf = W._pdf(tmp_path, "plein.pdf")
    with W._window(browser, tmp_path, pdf) as (proc, page):
        hwnd = _main(proc.pid)
        before = _rect(hwnd)
        screen = _screen_of(hwnd)
        assert before != screen, "precondition: the window already covers its whole screen"
        _press_f11(page)
        assert _until(lambda: _rect(hwnd) == screen), f"F11 left the window at {_rect(hwnd)}, screen {screen}"
        _press_f11(page)
        assert _until(lambda: _rect(hwnd) == before), f"F11 again left the window at {_rect(hwnd)}, not {before}"
        _close(proc)


def test_a_window_closed_full_screen_opens_full_screen(browser, tmp_path, _preferences_file):
    pdf = W._pdf(tmp_path, "garde.pdf")
    with W._window(browser, tmp_path, pdf) as (proc, page):
        hwnd = _main(proc.pid)
        screen = _screen_of(hwnd)
        _press_f11(page)
        assert _until(lambda: _rect(hwnd) == screen), "precondition: F11 did not put the window full screen"
        _close(proc)
    assert _kept(_preferences_file)["etat"] == "plein_ecran"
    with W._window(browser, tmp_path, pdf) as (proc, _page):
        hwnd = _main(proc.pid)
        assert _until(lambda: _rect(hwnd) == _screen_of(hwnd)), "the window closed full screen opened otherwise"
        _close(proc)


def test_f11_pressed_in_a_second_tab_puts_the_window_full_screen(browser, tmp_path, _preferences_file):
    first, second = W._pdf(tmp_path, "un.pdf"), W._pdf(tmp_path, "deux.pdf")
    with W._window(browser, tmp_path, first) as (proc, page):
        hwnd = _main(proc.pid)
        screen = _screen_of(hwnd)
        page.wait_for_function("() => !!(window.Editor && Editor.tabs && Editor.tabs.openPath)", timeout=20000)
        tabs, frame = _open(page, second, 2)
        assert tabs[-1]["kind"] == "frame", "precondition: deux.pdf did not open in a tab of its own"
        frame.locator("#viewer").click(position={"x": 5, "y": 5})
        page.keyboard.press("F11")
        assert _until(lambda: _rect(hwnd) == screen), f"F11 in the second tab left the window at {_rect(hwnd)}"
        _close(proc)

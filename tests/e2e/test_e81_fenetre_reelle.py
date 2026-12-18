"""Step 81 in the real pywebview window: F5 puts the window full screen for the mode « Présentation »,
Échap gives it back; in a second tab the bar of the tabs is hidden while the tab presents.

Skipped unless EDITOR_TEST_REAL_WINDOW=1 (model: tests/e2e/test_fix_plein_ecran_f11.py).
"""

from __future__ import annotations

import os

import pytest

import test_e19_fermeture as W
from test_e34_onglets import _open
from test_e67_fenetre_reelle import _close, _main, _rect
from test_fix_plein_ecran_f11 import _screen_of, _until

pytestmark = pytest.mark.skipif(os.environ.get("EDITOR_TEST_REAL_WINDOW") != "1",
                                reason="set EDITOR_TEST_REAL_WINDOW=1 to drive the real window")

ON = "() => document.documentElement.classList.contains('e81-on')"
OFF = "() => !document.documentElement.classList.contains('e81-on')"


def _ready(page) -> None:
    page.wait_for_function("() => !!(window.pywebview && window.pywebview.api"
                           " && window.pywebview.api.toggle_full_screen && window.Editor && Editor.presentation"
                           " && Editor.state.doc)", timeout=20000)


def test_f5_puts_the_window_full_screen_and_escape_gives_it_back(browser, tmp_path, _preferences_file):
    pdf = W._pdf(tmp_path, "presente.pdf")
    with W._window(browser, tmp_path, pdf) as (proc, page):
        hwnd = _main(proc.pid)
        before = _rect(hwnd)
        screen = _screen_of(hwnd)
        assert before != screen, "precondition: the window already covers its whole screen"
        _ready(page)
        page.locator("#viewer").click(position={"x": 5, "y": 5})
        page.keyboard.press("F5")
        page.wait_for_function(ON)
        assert _until(lambda: _rect(hwnd) == screen), f"F5 left the window at {_rect(hwnd)}, screen {screen}"
        page.keyboard.press("Escape")
        page.wait_for_function(OFF)
        assert _until(lambda: _rect(hwnd) == before), f"Échap left the window at {_rect(hwnd)}, not {before}"
        _close(proc)


def test_f5_in_a_window_already_full_screen_keeps_it_full_screen(browser, tmp_path, _preferences_file):
    pdf = W._pdf(tmp_path, "deja.pdf")
    with W._window(browser, tmp_path, pdf) as (proc, page):
        hwnd = _main(proc.pid)
        before = _rect(hwnd)
        screen = _screen_of(hwnd)
        _ready(page)
        page.locator("#viewer").click(position={"x": 5, "y": 5})
        page.keyboard.press("F11")
        assert _until(lambda: _rect(hwnd) == screen), "precondition: F11 did not put the window full screen"
        page.keyboard.press("F5")
        page.wait_for_function(ON)
        page.wait_for_timeout(1500)
        assert _rect(hwnd) == screen, "F5 took the window out of its full screen"
        page.keyboard.press("Escape")
        page.wait_for_function(OFF)
        page.wait_for_timeout(1000)
        assert _rect(hwnd) == screen, "Échap took the window out of the full screen of F11"
        page.keyboard.press("F11")
        assert _until(lambda: _rect(hwnd) == before)
        _close(proc)


def test_a_second_tab_presents_without_the_bar_of_the_tabs(browser, tmp_path, _preferences_file):
    first, second = W._pdf(tmp_path, "un.pdf"), W._pdf(tmp_path, "deux.pdf")
    with W._window(browser, tmp_path, first) as (proc, page):
        hwnd = _main(proc.pid)
        before = _rect(hwnd)
        screen = _screen_of(hwnd)
        page.wait_for_function("() => !!(window.Editor && Editor.tabs && Editor.tabs.openPath)", timeout=20000)
        tabs, frame = _open(page, second, 2)
        assert tabs[-1]["kind"] == "frame", "precondition: deux.pdf did not open in a tab of its own"
        frame.wait_for_function("() => !!(window.Editor && Editor.presentation && Editor.state.doc)", timeout=20000)
        frame.locator("#viewer").click(position={"x": 5, "y": 5})
        page.keyboard.press("F5")
        frame.wait_for_function(ON)
        page.wait_for_function("() => document.documentElement.classList.contains('e81-host')")
        assert _until(lambda: _rect(hwnd) == screen), f"F5 in the second tab left the window at {_rect(hwnd)}"
        assert page.evaluate("() => getComputedStyle(document.getElementById('e34-bar')).display") == "none"
        page.keyboard.press("Escape")
        frame.wait_for_function(OFF)
        page.wait_for_function("() => !document.documentElement.classList.contains('e81-host')")
        assert _until(lambda: _rect(hwnd) == before), f"Échap left the window at {_rect(hwnd)}, not {before}"
        assert page.evaluate("() => getComputedStyle(document.getElementById('e34-bar')).display") != "none"
        _close(proc)

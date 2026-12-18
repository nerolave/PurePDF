"""Step 67, point 5 in the real pywebview window: place, size and state kept from one launch to the next.

Skipped unless EDITOR_TEST_REAL_WINDOW=1 (model: tests/e2e/test_e19_fermeture.py). The window is moved
and sized by Windows itself (SetWindowPos, ShowWindow), closed by WM_CLOSE as by its cross, then the
application is launched again on the same store of preferences (EDITEUR_PDF_PREFERENCES, set for every
test): the new window must stand where the old one was left. A place kept on a screen unplugged since
(far left of every screen) opens centred on the primary screen.
"""

from __future__ import annotations

import ctypes
import json
import os
import time
from ctypes import wintypes

import pytest

import test_e19_fermeture as W
from test_e22_fenetre_reelle import _area, _windows

pytestmark = pytest.mark.skipif(os.environ.get("EDITOR_TEST_REAL_WINDOW") != "1",
                                reason="set EDITOR_TEST_REAL_WINDOW=1 to drive the real window")

user32 = ctypes.windll.user32
SW_MAXIMIZE = 3
SWP_NOZORDER, SWP_NOACTIVATE = 0x0004, 0x0010


def _physical():
    """Read and set the bounds in the pixels of the screen, as WinForms in the editor does."""
    with_context = getattr(user32, "SetThreadDpiAwarenessContext", None)
    if with_context is not None:
        with_context.restype = ctypes.c_void_p
        with_context(ctypes.c_void_p(-4))  # DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2


def _main(pid: int) -> int:
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        found = _windows(pid)
        if found:
            return max(found, key=_area)
        time.sleep(0.3)
    raise AssertionError("no window of the editor")


def _rect(hwnd: int) -> tuple[int, int, int, int]:
    _physical()
    r = wintypes.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(r))
    return r.left, r.top, r.right - r.left, r.bottom - r.top


def _close(proc) -> None:
    assert W._close_windows_of(proc.pid) >= 1
    proc.wait(timeout=30)


def _kept(prefs) -> dict:
    return json.loads((prefs.parent / "fenetre.json").read_text(encoding="utf-8"))["fenetre"]


def _primary() -> tuple[int, int, int, int]:
    _physical()
    r = wintypes.RECT()
    user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(r), 0)  # SPI_GETWORKAREA, primary screen
    return r.left, r.top, r.right - r.left, r.bottom - r.top


def test_a_window_moved_and_sized_opens_there_again(browser, tmp_path, _preferences_file):
    pdf = W._pdf(tmp_path, "place.pdf")
    ax, ay, aw, ah = _primary()
    wanted = (ax + 130, ay + 70, min(1100, aw - 200), min(760, ah - 120))
    with W._window(browser, tmp_path, pdf) as (proc, _page):
        hwnd = _main(proc.pid)
        _physical()
        assert user32.SetWindowPos(hwnd, 0, *wanted, SWP_NOZORDER | SWP_NOACTIVATE)
        time.sleep(0.5)
        assert _rect(hwnd) == wanted, "precondition: Windows did not move the window"
        _close(proc)
    kept = _kept(_preferences_file)
    assert (kept["x"], kept["y"], kept["largeur"], kept["hauteur"], kept["etat"]) == (*wanted, "normale")
    with W._window(browser, tmp_path, pdf) as (proc, _page):
        assert _rect(_main(proc.pid)) == wanted
        _close(proc)


def test_a_maximized_window_opens_maximized_and_restores_to_its_size(browser, tmp_path, _preferences_file):
    pdf = W._pdf(tmp_path, "agrandie.pdf")
    ax, ay, aw, ah = _primary()
    normal = (ax + 90, ay + 60, min(1000, aw - 200), min(700, ah - 120))
    with W._window(browser, tmp_path, pdf) as (proc, _page):
        hwnd = _main(proc.pid)
        _physical()
        user32.SetWindowPos(hwnd, 0, *normal, SWP_NOZORDER | SWP_NOACTIVATE)
        time.sleep(0.3)
        user32.ShowWindow(hwnd, SW_MAXIMIZE)
        time.sleep(0.5)
        assert user32.IsZoomed(hwnd), "precondition: Windows did not maximize the window"
        _close(proc)
    assert _kept(_preferences_file)["etat"] == "agrandie"
    with W._window(browser, tmp_path, pdf) as (proc, _page):
        hwnd = _main(proc.pid)
        assert user32.IsZoomed(hwnd), "the window kept maximized opened normal"
        user32.ShowWindow(hwnd, 9)  # SW_RESTORE: back to the size it had before
        time.sleep(0.5)
        assert _rect(hwnd) == normal
        _close(proc)


def test_a_place_on_an_unplugged_screen_opens_on_the_primary_screen(browser, tmp_path, _preferences_file):
    pdf = W._pdf(tmp_path, "ecran.pdf")
    _preferences_file.parent.mkdir(parents=True, exist_ok=True)
    (_preferences_file.parent / "fenetre.json").write_text(json.dumps(
        {"fenetre": {"x": -30000, "y": 200, "largeur": 1000, "hauteur": 700, "etat": "normale"}}), encoding="utf-8")
    ax, ay, aw, ah = _primary()
    with W._window(browser, tmp_path, pdf) as (proc, _page):
        x, y, w, h = _rect(_main(proc.pid))
        assert (w, h) == (1000, 700)
        assert ax <= x and x + w <= ax + aw and ay <= y and y + h <= ay + ah, ((x, y, w, h), (ax, ay, aw, ah))
        _close(proc)

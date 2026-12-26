"""The buttons of the window in full screen (plein_ecran.js), and a window closed during « Présentation ».

Full screen, the window has no title bar: the human lost the ways to reduce and to close it
(2026-12-26). The buttons show when the full screen starts, then when the mouse touches the top of the
screen. The first tests run in Chromium with a native API of the test; the last ones, skipped unless
EDITOR_TEST_REAL_WINDOW=1, drive the real pywebview window by real clicks in its page.
"""

from __future__ import annotations

import ctypes
import os

import pytest
from playwright.sync_api import expect

import test_e19_fermeture as W
from test_e34_onglets import ROTATE
from test_e34_onglets import _open as _open_tab
from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401 - autouse: never the real folder of the preferences
from test_e67_fenetre_reelle import _close, _kept, _main, _physical, _rect
from test_e71_glisser_au_doigt import finger_page  # noqa: F401
from test_e81_presentation import _enter
from test_e81_presentation import _open as _open_here
from test_fix_plein_ecran_f11 import _press_f11, _screen_of, _until

real_window = pytest.mark.skipif(os.environ.get("EDITOR_TEST_REAL_WINDOW") != "1",
                                 reason="set EDITOR_TEST_REAL_WINDOW=1 to drive the real window")

NAMES = ["Réduire", "Quitter le plein écran (F11)", "Fermer PurePDF (Alt+F4)"]
# the native API of the window: what the page asked is kept in __asked, full screen in __full
NATIVE = """(full) => {
  window.__full = full; window.__asked = [];
  const ask = (name, act) => (...args) => { window.__asked.push([name, ...args]); if (act) act(); return Promise.resolve(true); };
  window.pywebview = { api: {
    toggle_full_screen: ask('toggle_full_screen', () => { window.__full = !window.__full; }),
    is_full_screen: () => Promise.resolve(window.__full),
    minimize_window: ask('minimize_window'), ask_close: ask('ask_close') } };
  window.dispatchEvent(new Event('pywebviewready'));
}"""


def _buttons(page):
    return page.locator("#fs-buttons")


def _full(page, full=True):
    page.mouse.move(400, 400)
    page.evaluate(NATIVE, full)
    page.wait_for_timeout(100)


SHOWN = """() => { const b = document.getElementById('fs-buttons'); if (!b) return false;
  const s = getComputedStyle(b); return s.display !== 'none' && s.pointerEvents === 'auto'; }"""


def _shown(page, timeout=5000):
    page.wait_for_function(SHOWN, timeout=timeout)


def _gone(page, timeout=5000):
    page.wait_for_function("() => !(%s)()" % SHOWN, timeout=timeout)


def _wait_gone(page):
    # the page learns the full screen a moment after the window: not shown yet is not gone
    _shown(page)
    _gone(page, 7000)


def test_no_button_while_the_window_has_its_title_bar(page, ui):
    _open_here(page, ui)
    _full(page, False)
    page.mouse.move(500, 0)
    page.wait_for_timeout(300)
    assert _buttons(page).count() == 0


def test_the_buttons_show_at_the_start_then_at_the_top_of_the_screen(page, ui):
    _open_here(page, ui)
    _full(page)
    _shown(page)   # the start of the full screen says how to leave
    assert _buttons(page).locator("button").evaluate_all("(b) => b.map((x) => x.title)") == NAMES
    box, size = _buttons(page).bounding_box(), page.viewport_size
    assert box["y"] == 0 and box["x"] + box["width"] == size["width"]
    _wait_gone(page)
    page.mouse.move(400, 60)
    page.wait_for_timeout(300)
    assert not page.evaluate(SHOWN)    # near the top is not the top
    page.mouse.move(400, 0)
    _shown(page)
    page.mouse.move(size["width"] - 60, 20, steps=8)
    page.wait_for_timeout(1000)
    _shown(page)   # they stay under the mouse
    page.mouse.move(400, 400)
    _gone(page, 2000)


@pytest.mark.parametrize("name, call", [("Réduire", "minimize_window"), ("Fermer PurePDF (Alt+F4)", "ask_close"),
                                        ("Quitter le plein écran (F11)", "toggle_full_screen")])
def test_each_button_asks_the_window(page, ui, name, call):
    _open_here(page, ui)
    _full(page)
    page.mouse.move(400, 0)
    page.get_by_role("button", name=name, exact=True).click()
    page.wait_for_function("() => window.__asked.length > 0")
    assert page.evaluate("window.__asked") == [[call]]
    page.mouse.move(400, 400)
    page.mouse.move(400, 0)
    if call == "toggle_full_screen":         # the title bar is back: no button any more
        page.wait_for_timeout(300)
        assert not page.evaluate(SHOWN)
    else:
        _shown(page)


def test_f11_shows_and_takes_away_the_buttons(page, ui):
    _open_here(page, ui)
    _full(page, False)
    page.keyboard.press("F11")
    _shown(page)
    page.keyboard.press("F11")
    _gone(page, 1000)


def test_a_drag_to_the_top_calls_no_button(page, ui):
    _open_here(page, ui)
    _full(page)
    _wait_gone(page)
    page.mouse.move(500, 400)
    page.mouse.down()
    page.mouse.move(500, 0, steps=6)
    page.wait_for_timeout(200)
    assert not page.evaluate(SHOWN)
    page.mouse.up()


def test_a_press_on_a_button_keeps_the_focus_of_the_text(page, ui):
    _open_here(page, ui)
    _full(page)
    page.evaluate("() => { const t = document.createElement('textarea'); t.id = 'typed'; document.body.appendChild(t); t.focus(); }")
    page.mouse.move(400, 0)
    page.locator("#fs-minimize").click()
    assert page.evaluate("document.activeElement.id") == "typed"


def test_tab_reaches_the_buttons_and_enter_presses_one(page, ui):
    _open_here(page, ui)
    _full(page)
    _wait_gone(page)
    page.evaluate("() => { const b = document.createElement('button'); b.id = 'before'; document.getElementById('fs-buttons').before(b); b.focus(); }")
    page.keyboard.press("Tab")
    assert page.evaluate("document.activeElement.id") == "fs-minimize"
    _shown(page)
    page.keyboard.press("Tab")
    page.keyboard.press("Enter")
    page.wait_for_function("() => window.__asked.length > 0")
    assert page.evaluate("window.__asked") == [["toggle_full_screen"]]
    _gone(page)
    page.evaluate("document.getElementById('before').focus()")
    page.keyboard.press("Tab")               # out of the full screen, Tab meets none of them
    assert not page.evaluate("document.activeElement.id").startswith("fs-")


def test_a_finger_at_the_top_calls_the_buttons_and_a_tap_presses_one(finger_page):
    page = finger_page
    page.evaluate(NATIVE, True)
    _shown(page)
    _wait_gone(page)
    page.touchscreen.tap(300, 60)
    page.wait_for_timeout(300)
    assert not page.evaluate(SHOWN)
    page.touchscreen.tap(300, 6)
    _shown(page)
    box = page.locator("#fs-leave").bounding_box()
    page.touchscreen.tap(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    page.wait_for_function("() => window.__asked.length > 0")
    assert page.evaluate("window.__asked") == [["toggle_full_screen"]]


def test_the_bar_of_the_editor_keeps_its_clicks(page, ui):
    _open_here(page, ui)
    _full(page)
    _wait_gone(page)
    theme = page.evaluate("document.documentElement.dataset.theme")
    page.locator("#btn-theme").click()       # a button of the bar, reached from the page
    assert page.evaluate("document.documentElement.dataset.theme") != theme
    assert not page.evaluate(SHOWN)


def test_the_presentation_has_no_button_and_names_its_full_screen(page, ui):
    _open_here(page, ui)
    _full(page, False)
    # a window smaller than its screen, else F5 finds it full screen already and asks nothing
    page.evaluate("() => Object.defineProperty(window, 'screen', { value: { width: 4000, height: 3000 } })")
    _enter(page)
    page.wait_for_function("() => window.__asked.length > 0")
    assert page.evaluate("window.__asked[0]") == ["toggle_full_screen", "presentation"]
    page.wait_for_function("() => !!document.getElementById('fs-buttons')")
    page.mouse.move(400, 0)
    page.wait_for_timeout(300)
    assert not page.evaluate(SHOWN)


# ---- the real window -------------------------------------------------------------------------------

def _mouse_away():
    """The real mouse of the PC off the top of the screen, where it keeps the buttons shown."""
    _physical()
    ctypes.windll.user32.SetCursorPos(700, 600)


def _full_real(page, hwnd):
    _mouse_away()
    screen = _screen_of(hwnd)
    page.locator("#viewer").hover(position={"x": 200, "y": 200})
    _press_f11(page)
    assert _until(lambda: _rect(hwnd) == screen), "precondition: F11 did not put the window full screen"
    return screen


@real_window
def test_the_buttons_leave_the_full_screen_and_reduce_the_window(browser, tmp_path, _preferences_file):
    pdf = W._pdf(tmp_path, "boutons.pdf")
    with W._window(browser, tmp_path, pdf) as (proc, page):
        hwnd = _main(proc.pid)
        before = _rect(hwnd)
        screen = _full_real(page, hwnd)
        _wait_gone(page)
        page.mouse.move(400, 0)
        _shown(page)
        page.locator("#fs-minimize").click()
        assert _until(lambda: bool(ctypes.windll.user32.IsIconic(hwnd))), "« Réduire » left the window on the screen"
        _physical()
        ctypes.windll.user32.ShowWindow(hwnd, 9)  # SW_RESTORE, as a click in the taskbar
        assert _until(lambda: _rect(hwnd) == screen), f"back from the taskbar at {_rect(hwnd)}, not full screen"
        page.mouse.move(400, 300)
        page.mouse.move(400, 0)
        page.locator("#fs-leave").click()
        assert _until(lambda: _rect(hwnd) == before), f"the window left the full screen at {_rect(hwnd)}, not {before}"
        page.mouse.move(400, 300)
        page.mouse.move(400, 0)
        page.wait_for_timeout(500)
        assert not page.evaluate(SHOWN)
        _close(proc)


@real_window
def test_a_window_opened_full_screen_shows_the_buttons_and_closes_by_its_own(browser, tmp_path, _preferences_file):
    pdf = W._pdf(tmp_path, "rouverte.pdf")
    with W._window(browser, tmp_path, pdf) as (proc, page):
        _full_real(page, _main(proc.pid))
        _close(proc)
    assert _kept(_preferences_file)["etat"] == "plein_ecran", "F11 is still kept from one launch to the next"
    with W._window(browser, tmp_path, pdf) as (proc, page):
        hwnd = _main(proc.pid)
        assert _until(lambda: _rect(hwnd) == _screen_of(hwnd)), "precondition: it did not open full screen"
        page.wait_for_function("() => !!document.getElementById('fs-buttons')", timeout=10000)
        page.mouse.move(400, 300)
        page.mouse.move(400, 0)
        page.locator("#fs-close").click()
        proc.wait(timeout=30)


@real_window
def test_the_close_button_asks_before_losing_a_change(browser, tmp_path, _preferences_file):
    pdf = W._pdf(tmp_path, "modifie.pdf")
    with W._window(browser, tmp_path, pdf) as (proc, page):
        hwnd = _main(proc.pid)
        _full_real(page, hwnd)
        page.evaluate(ROTATE)
        page.wait_for_function("Editor.state.doc.modified")
        page.mouse.move(400, 0)
        page.locator("#fs-close").click()
        expect(page.locator("dialog[open]")).to_be_visible(timeout=10000)
        assert proc.poll() is None
        page.locator("dialog[open]").get_by_role("button", name="Annuler", exact=True).click()
        page.wait_for_timeout(500)
        # the page still answers the window: the closing refused left evaluate_js whole
        page.mouse.move(400, 300)
        page.mouse.move(400, 0)
        page.locator("#fs-close").click()
        page.locator("dialog[open]").get_by_role("button", name="Ne pas enregistrer").click()
        proc.wait(timeout=30)


@real_window
@pytest.mark.parametrize("maximized", [False, True])
def test_a_window_closed_during_the_presentation_opens_as_before_it(browser, tmp_path, _preferences_file, maximized):
    pdf = W._pdf(tmp_path, "presente.pdf")
    user32 = ctypes.windll.user32
    with W._window(browser, tmp_path, pdf) as (proc, page):
        hwnd = _main(proc.pid)
        normal = _rect(hwnd)
        if maximized:
            user32.ShowWindow(hwnd, 3)
            assert _until(lambda: bool(user32.IsZoomed(hwnd)))
        screen = _screen_of(hwnd)
        page.wait_for_function("() => !!(window.pywebview && window.pywebview.api && window.pywebview.api.toggle_full_screen)")
        _enter(page)
        assert _until(lambda: _rect(hwnd) == screen), "precondition: F5 did not put the window full screen"
        page.wait_for_timeout(500)
        _close(proc)
    kept = _kept(_preferences_file)
    assert kept["etat"] == ("agrandie" if maximized else "normale")
    assert (kept["x"], kept["y"], kept["largeur"], kept["hauteur"]) == normal
    with W._window(browser, tmp_path, pdf) as (proc, page):
        hwnd = _main(proc.pid)
        page.wait_for_timeout(1500)
        assert _rect(hwnd) != _screen_of(hwnd), "it opened again full screen"
        assert bool(user32.IsZoomed(hwnd)) is maximized
        _close(proc)


@real_window
def test_in_a_second_tab_the_buttons_show_and_the_presentation_is_not_kept(browser, tmp_path, _preferences_file):
    first, second = W._pdf(tmp_path, "un.pdf"), W._pdf(tmp_path, "deux.pdf")
    with W._window(browser, tmp_path, first) as (proc, page):
        hwnd = _main(proc.pid)
        normal, screen = _rect(hwnd), _screen_of(hwnd)
        page.wait_for_function("() => !!(window.Editor && Editor.tabs && Editor.tabs.openPath)", timeout=20000)
        tabs, frame = _open_tab(page, second, 2)
        assert tabs[-1]["kind"] == "frame", "precondition: deux.pdf did not open in a tab of its own"
        _mouse_away()
        frame.locator("#viewer").click(position={"x": 5, "y": 5})
        page.keyboard.press("F11")
        assert _until(lambda: _rect(hwnd) == screen), "precondition: F11 did not put the window full screen"
        _wait_gone(page)
        page.mouse.move(400, 0)
        _shown(page)
        page.mouse.move(400, 500, steps=6)          # into the frame, which tells the host nothing
        _gone(page, 2000)
        assert frame.locator("#fs-buttons").count() == 0
        page.mouse.move(400, 0)
        page.locator("#fs-leave").click()
        assert _until(lambda: _rect(hwnd) == normal)
        frame.locator("#viewer").click(position={"x": 5, "y": 5})
        page.keyboard.press("F5")
        assert _until(lambda: _rect(hwnd) == screen), "precondition: F5 did not put the window full screen"
        page.wait_for_timeout(500)
        _close(proc)
    assert _kept(_preferences_file)["etat"] == "normale"

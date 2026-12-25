"""Step 89, recette points 1 to 5, 7 and 8 in Chromium: the bar of the mode « Présentation ».

1. #e89-bar at the bottom: zoom, one page, two pages, laser, number of the page, exit. It fades when
   the mouse is still, never under the mouse nor with the keyboard in it, and comes back with the
   mouse, a finger or a key.
2. Zoom by the bar, the keys, Ctrl and the wheel, two fingers; the page stays centred, and moves when
   it is larger than the screen.
3. The background of the theme by default, black at the choice of « Options », kept.
4. One or two pages side by side at any zoom, an exact number, arrows that go as far.
5. The laser follows the mouse or the finger over the pages, and leaves nothing in the document.
7. Échap leaves the laser first, then the mode.
Point 6 (annotations): test_e89_annotations.py.
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path

import pytest
from playwright.sync_api import expect

from options_fenetre import fenetre, fermer, ouvrir, rubrique, theme
from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401 - autouse: never the real folder of the preferences
from test_e71_glisser_au_doigt import finger_page  # noqa: F401
from test_e72_pincer import pinch, touches
from test_e81_presentation import ROWS, SHOWN, _enter, _open, _state

ON = "() => document.documentElement.classList.contains('e81-on')"
OFF = "() => !document.documentElement.classList.contains('e81-on')"
AWAY = "() => document.getElementById('e89-dock').classList.contains('e89-away')"
HERE = "() => !document.getElementById('e89-dock').classList.contains('e89-away')"
NBSP = "\u00a0"

# the box of page i on the screen, and the screen
PLACE = """(i) => { const r = document.querySelectorAll('#page-column > .page-slot')[i].getBoundingClientRect();
  const v = document.getElementById('viewer');
  return {x: r.left, y: r.top, w: r.width, h: r.height, sw: v.clientWidth, sh: v.clientHeight}; }"""


def bar(page):
    return page.get_by_role("group", name="Barre de la présentation")


def press(page, name):
    bar(page).get_by_role("button", name=name, exact=True).click()
    page.wait_for_timeout(120)


def in_the_window(page):
    """No full screen of the browser: the real window never asks for it (it has its own,
    toggle_full_screen); under it Playwright refuses a new size, and the finger of DevTools scrolls nothing."""
    page.evaluate("() => { document.documentElement.requestFullscreen = () => Promise.reject(new Error('no')); }")


def where(page) -> str:
    return page.locator("#e89-where").inner_text()


def key(page, name):
    page.keyboard.press(name)
    page.wait_for_timeout(120)


def centred(page, i, tolerance=2):
    p = page.evaluate(PLACE, i)
    assert abs(p["x"] + p["w"] / 2 - p["sw"] / 2) <= tolerance, p
    assert abs(p["y"] + p["h"] / 2 - p["sh"] / 2) <= tolerance, p


# ---- point 1 ------------------------------------------------------------------------------

def test_the_bar_holds_its_buttons_and_none_without_effect(page, ui):
    _open(page, ui)
    expect(page.locator("#e89-bar")).to_be_hidden()
    _enter(page)
    expect(bar(page)).to_be_visible()
    names = bar(page).locator("button:visible").evaluate_all("(b) => b.map((x) => x.getAttribute('aria-label'))")
    assert names == ["Zoom arrière", "Zoom avant", "Une page", "Deux pages côte à côte", "Surligneur",
                     "Surligner en jaune", "Surligner en vert", "Surligner en rose", "Surligner en bleu", "Raturer",
                     "Commenter", "Afficher les commentaires", "Pointeur laser", "Remplir", "Quitter la présentation"]
    assert where(page) == "1 / 8"
    box, size = page.locator("#e89-bar").bounding_box(), page.viewport_size
    assert abs(box["x"] + box["width"] / 2 - size["width"] / 2) <= 1
    assert size["height"] - 60 < box["y"] + box["height"] < size["height"]
    press(page, "Quitter la présentation")
    page.wait_for_function(OFF)
    expect(page.locator("#e89-bar")).to_be_hidden()


def test_the_bar_fades_when_the_mouse_is_still_and_comes_back(page, ui):
    _open(page, ui)
    _enter(page)
    page.mouse.move(300, 200)
    page.wait_for_function(AWAY, timeout=4000)
    page.mouse.move(305, 200)
    page.wait_for_function(HERE, timeout=1000)
    page.wait_for_function(AWAY, timeout=4000)
    page.keyboard.press("ArrowRight")
    page.wait_for_function(HERE, timeout=1000)
    # a click where the faded bar was presses none of its buttons
    page.wait_for_function(AWAY, timeout=4000)
    hit = page.evaluate("""() => { const r = document.querySelector('#e89-bar [data-act=quit]').getBoundingClientRect();
      return !!document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2).closest('#e89-bar'); }""")
    assert hit is False


def test_the_bar_stays_under_the_mouse_and_with_the_keyboard_in_it(page, ui):
    _open(page, ui)
    _enter(page)
    bar(page).get_by_role("button", name="Zoom avant").hover()
    page.wait_for_timeout(3600)
    assert page.evaluate(HERE)
    page.mouse.move(300, 200)
    page.keyboard.press("Tab")
    expect(bar(page).get_by_role("button", name="Zoom arrière")).to_be_focused()
    page.wait_for_timeout(3600)
    assert page.evaluate(HERE)
    for _ in range(15):
        page.keyboard.press("Tab")   # past the last button: out of the bar
    assert page.evaluate("document.activeElement === document.body")
    page.wait_for_function(AWAY, timeout=4000)


def test_the_keyboard_presses_a_button_and_the_arrows_still_turn_the_pages(page, ui):
    _open(page, ui)
    _enter(page)
    for _ in range(4):
        page.keyboard.press("Tab")
    expect(bar(page).get_by_role("button", name="Deux pages côte à côte")).to_be_focused()
    key(page, "Enter")
    assert page.evaluate(ROWS) == 4 and where(page) == "1 et 2 / 8"
    key(page, "ArrowRight")
    assert where(page) == "3 et 4 / 8"
    key(page, "1")
    # a click of the mouse leaves no focus: Entrée turns the page, it does not press the button again
    press(page, "Zoom arrière")
    before = where(page)
    factor = page.locator("#e89-zoom").inner_text()
    key(page, "Enter")
    assert where(page) != before and page.locator("#e89-zoom").inner_text() == factor


# ---- point 2 ------------------------------------------------------------------------------

def test_the_zoom_of_the_bar_keeps_the_page_centred(page, ui):
    _open(page, ui)
    _enter(page)
    key(page, "ArrowRight")
    start = _state(page)["zoom"]
    while page.evaluate(PLACE, 1)["h"] > page.evaluate(PLACE, 1)["sh"]:
        press(page, "Zoom arrière")
    assert _state(page)["zoom"] < start
    centred(page, 1)
    assert where(page) == "2 / 8"
    assert page.locator("#e89-zoom").inner_text() == f"{round(_state(page)['zoom'] * 100)}{NBSP}%"
    assert page.evaluate(ROWS) == 8, "one page per row whatever the zoom"
    for shortcut, page_shown in [("Home", 0), ("ArrowRight", 1), ("End", 7), ("ArrowLeft", 6)]:
        key(page, shortcut)   # the first and the last page too reach the middle of the screen
        centred(page, page_shown)
        assert where(page) == f"{page_shown + 1} / 8"
    key(page, "0")
    assert abs(_state(page)["zoom"] - start) < 1e-6
    assert where(page) == "7 / 8"


def test_a_page_larger_than_the_screen_moves_under_the_mouse_and_the_keys(page, ui):
    _open(page, ui)
    _enter(page)
    for _ in range(3):
        press(page, "Zoom avant")
    p = page.evaluate(PLACE, 0)
    assert p["w"] > p["sw"] and p["x"] < 0 < p["x"] + p["w"] - p["sw"], "the zoom goes to the middle of the screen"
    page.mouse.move(600, 300)
    page.mouse.down()
    page.mouse.move(500, 250, steps=4)
    page.mouse.up()
    q = page.evaluate(PLACE, 0)
    assert abs(q["x"] - p["x"] + 100) <= 1 and abs(q["y"] - p["y"] + 50) <= 1, (p, q)
    page.mouse.move(700, 400)   # released: the page no longer follows
    assert page.evaluate(PLACE, 0) == q
    key(page, "Shift+ArrowLeft")
    assert page.evaluate(PLACE, 0)["x"] > q["x"] + 50
    assert where(page) == "1 / 8"


def test_ctrl_and_the_wheel_zoom_around_the_mouse(page, ui):
    _open(page, ui)
    _enter(page)
    start = _state(page)["zoom"]
    page.mouse.move(200, 300)
    before = page.evaluate(PLACE, 0)
    page.keyboard.down("Control")
    page.mouse.wheel(0, -100)
    page.wait_for_function("(z) => Editor.state.zoom > z", arg=start)
    after = page.evaluate(PLACE, 0)
    fraction = lambda p: ((200 - p["x"]) / p["w"], (300 - p["y"]) / p["h"])  # noqa: E731
    assert fraction(after) == pytest.approx(fraction(before), abs=0.01)
    for _ in range(12):
        page.mouse.wheel(0, 100)
        page.wait_for_timeout(40)
    page.keyboard.up("Control")
    assert _state(page)["zoom"] == 0.25
    centred(page, 0)
    assert page.evaluate(ROWS) == 8
    key(page, "Escape")
    page.wait_for_function(OFF)


def test_a_zoom_chosen_stays_when_the_window_changes_size(page, ui):
    in_the_window(page)
    _open(page, ui)
    _enter(page)
    for _ in range(5):
        press(page, "Zoom arrière")
    zoom = _state(page)["zoom"]
    page.set_viewport_size({"width": 1000, "height": 640})
    page.wait_for_timeout(300)
    assert _state(page)["zoom"] == zoom
    if page.evaluate(PLACE, 0)["h"] <= 640:
        centred(page, 0)


def test_the_editor_comes_back_as_it_was_after_a_zoom_and_two_pages(page, ui):
    _open(page, ui)
    before = _state(page)
    _enter(page)
    press(page, "Deux pages côte à côte")
    press(page, "Zoom avant")
    key(page, "ArrowRight")
    key(page, "1")
    key(page, "Escape")
    page.wait_for_function(OFF)
    page.wait_for_timeout(200)
    after = _state(page)
    assert after["zoom"] == before["zoom"] and after["page"] == before["page"] and abs(after["top"] - before["top"]) < 2
    assert page.locator("#page-column").evaluate("(c) => getComputedStyle(c).display") == "flex"
    assert page.locator("#page-column").evaluate("(c) => getComputedStyle(c).paddingTop") == "0px"


def test_two_fingers_zoom_and_one_scrolls(finger_page, ui):  # noqa: F811
    page = finger_page
    in_the_window(page)
    _open(page, ui)
    _enter(page)
    start = _state(page)["zoom"]
    pinch(page, (640, 450), 400, 100)
    assert _state(page)["zoom"] < start / 2
    centred(page, 0)
    key(page, "0")
    top = _state(page)["top"]
    touches(page, "touchStart", [(640, 600)])
    for y in range(580, 200, -20):
        touches(page, "touchMove", [(640, y)])
        page.wait_for_timeout(16)
    touches(page, "touchEnd", [])
    page.wait_for_timeout(200)
    assert _state(page)["top"] > top + 200, "a finger no longer scrolls the presentation"


# ---- point 3 ------------------------------------------------------------------------------

BACK = "() => getComputedStyle(document.getElementById('viewer')).backgroundColor"
THEME = "() => getComputedStyle(document.body).backgroundColor"


def test_the_background_is_the_theme_and_black_is_a_choice_kept(page, ui):
    for name in ("clair", "sombre"):
        ouvrir(page)
        theme(page, name)
        fermer(page)
        if name == "clair":
            _open(page, ui)
        _enter(page)
        assert page.evaluate(BACK) == page.evaluate(THEME) != "rgb(0, 0, 0)"
        key(page, "Escape")
    ouvrir(page)
    rubrique(page, "Apparence")
    choice = fenetre(page).get_by_role("combobox", name="Fond de la présentation", exact=True)
    expect(choice).to_have_value("theme")
    choice.select_option(label="Noir")
    path = Path(os.environ["EDITEUR_PDF_PREFERENCES"]).parent / "options.json"
    deadline = time.monotonic() + 10
    while not path.is_file() or json.loads(path.read_text(encoding="utf-8")).get("reglages", {}).get("fond_presentation") != "noir":
        assert time.monotonic() < deadline
        time.sleep(0.05)
    fermer(page)
    _enter(page)
    assert page.evaluate(BACK) == "rgb(0, 0, 0)"
    key(page, "Escape")
    assert page.evaluate(BACK) != "rgb(0, 0, 0)"
    page.reload()
    page.wait_for_function("window.Editor && Editor.ready && Editor.reglage && Editor.reglage('fond_presentation') === 'noir'")


# ---- point 4 ------------------------------------------------------------------------------

def test_two_pages_hold_at_any_zoom_with_an_exact_number(page, ui):
    _open(page, ui, pages=5)
    _enter(page)
    press(page, "Deux pages côte à côte")
    two = bar(page).get_by_role("button", name="Deux pages côte à côte")
    one = bar(page).get_by_role("button", name="Une page", exact=True)
    expect(two).to_have_attribute("aria-pressed", "true")
    expect(one).to_have_attribute("aria-pressed", "false")
    key(page, "ArrowRight")
    assert where(page) == "3 et 4 / 5"
    for name, times in (("Zoom avant", 3), ("Zoom arrière", 6)):
        for _ in range(times):
            press(page, name)
            assert page.evaluate(ROWS) == 3, "the zoom changed the number of pages of a row"
            assert where(page) == "3 et 4 / 5"
    key(page, "ArrowRight")
    assert where(page) == "5 / 5"
    key(page, "ArrowLeft")
    assert where(page) == "3 et 4 / 5"
    key(page, "4")
    assert where(page) == "1 à 4 / 5"
    expect(two).to_have_attribute("aria-pressed", "false")
    expect(one).to_have_attribute("aria-pressed", "false")
    press(page, "Une page")
    expect(one).to_have_attribute("aria-pressed", "true")
    assert page.evaluate(ROWS) == 5


def test_the_number_follows_the_wheel_and_is_told(page, ui):
    _open(page, ui)
    _enter(page)
    for _ in range(6):
        press(page, "Zoom arrière")
    page.mouse.move(300, 300)
    for _ in range(3):
        page.mouse.wheel(0, 300)
        page.wait_for_timeout(150)
        assert where(page) == f"{page.evaluate(SHOWN) + 1} / 8"
    said = where(page).replace(" / ", " sur ")
    expect(page.locator("#e89-said")).to_have_text(f"Page {said}")


def test_the_buttons_do_not_move_while_the_number_grows(page, ui):
    _open(page, ui, pages=12)
    _enter(page)
    press(page, "Deux pages côte à côte")
    left = page.locator("#e89-bar").bounding_box()["x"]
    key(page, "End")
    assert where(page) == "11 et 12 / 12"
    assert abs(page.locator("#e89-bar").bounding_box()["x"] - left) < 0.6


def test_a_document_of_one_page_offers_no_second_page(page, ui):
    _open(page, ui, pages=1)
    _enter(page)
    two = bar(page).get_by_role("button", name="Deux pages côte à côte")
    expect(two).to_have_attribute("aria-disabled", "true")
    two.click(force=True)
    assert where(page) == "1 / 1"
    expect(bar(page).get_by_role("button", name="Une page", exact=True)).to_have_attribute("aria-pressed", "true")


def test_the_digits_of_a_french_keyboard_without_shift(page, ui):
    _open(page, ui)
    _enter(page)
    page.evaluate("""() => document.body.dispatchEvent(new KeyboardEvent('keydown',
      {key: 'é', code: 'Digit2', bubbles: true, cancelable: true}))""")
    page.wait_for_timeout(120)
    assert where(page) == "1 et 2 / 8"


# ---- points 5 and 7 -----------------------------------------------------------------------

DOT = """() => { const d = document.getElementById('e89-laser'); if (d.hidden) return null;
  const r = d.getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; }"""
CURSOR = "([x, y]) => getComputedStyle(document.elementFromPoint(x, y)).cursor"


def test_the_laser_follows_the_mouse_over_the_page_and_writes_nothing(page, ui):
    _open(page, ui)
    revision = page.evaluate("Editor.state.doc.revision")
    _enter(page)
    for _ in range(5):
        press(page, "Zoom arrière")   # a margin around the page
    sent = []
    page.on("request", lambda r: sent.append(r.url) if r.method != "GET" else None)
    press(page, "Pointeur laser")
    laser = bar(page).get_by_role("button", name="Pointeur laser")
    expect(laser).to_have_attribute("aria-pressed", "true")
    assert page.evaluate(DOT) is None, "the laser shows over the bar"
    p = page.evaluate(PLACE, 0)
    x, y = round(p["x"] + p["w"] / 2), round(p["sh"] / 2)
    for dx in (0, 15, -20):
        page.mouse.move(x + dx, y)
        assert page.evaluate(DOT) == pytest.approx([x + dx, y], abs=1)
        assert page.evaluate(CURSOR, [x + dx, y]) == "none"
    page.mouse.down()   # a press neither drags the page nor marks it
    page.mouse.move(x, y + 30, steps=3)
    page.mouse.up()
    assert page.evaluate(PLACE, 0) == p
    page.mouse.move(5, 200)   # the margin: no laser, the mouse keeps its cursor
    assert page.evaluate(DOT) is None
    assert page.evaluate(CURSOR, [5, 200]) == "default"
    # 7. Échap leaves the laser, then the mode
    key(page, "Escape")
    assert page.evaluate(ON) and page.evaluate("Editor.presentation.tool()") is None
    expect(laser).to_have_attribute("aria-pressed", "false")
    page.mouse.move(x, y)
    assert page.evaluate(DOT) is None
    key(page, "l")
    assert page.evaluate(DOT) == pytest.approx([x, y], abs=1)
    key(page, "ArrowRight")   # the keys still turn the pages
    assert where(page) == "2 / 8"
    key(page, "Escape")
    key(page, "Escape")
    page.wait_for_function(OFF)
    expect(page.locator("#e89-laser")).to_be_hidden()
    expect(page.locator("#doc-modified")).to_be_hidden()
    assert page.evaluate("Editor.state.doc.revision") == revision
    assert sent == [], sent
    _enter(page)
    assert page.evaluate("Editor.presentation.tool()") is None, "the laser came back by itself"


def test_the_laser_follows_a_finger_which_scrolls_nothing(finger_page, ui):  # noqa: F811
    page = finger_page
    in_the_window(page)
    _open(page, ui)
    _enter(page)
    box = bar(page).get_by_role("button", name="Pointeur laser").bounding_box()
    assert box["width"] >= 44 and box["height"] >= 44
    page.touchscreen.tap(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    page.wait_for_function("Editor.presentation.tool() === 'laser'")
    top = _state(page)["top"]
    touches(page, "touchStart", [(600, 500)])
    assert page.evaluate(DOT) == pytest.approx([600, 500], abs=1)
    for y in range(480, 280, -20):
        touches(page, "touchMove", [(600, y)])
        page.wait_for_timeout(16)
        assert page.evaluate(DOT) == pytest.approx([600, y], abs=1)
    touches(page, "touchEnd", [])
    page.wait_for_timeout(150)
    assert page.evaluate(DOT) is None
    assert _state(page)["top"] == top
    page.wait_for_function(AWAY, timeout=4000)
    page.touchscreen.tap(600, 300)
    page.wait_for_function(HERE, timeout=1000)


def test_the_hand_tool_of_the_editor_does_not_take_the_laser(page, ui):
    _open(page, ui)
    hand = page.get_by_role("button", name="Main", exact=True)
    hand.click()
    expect(hand).to_have_attribute("aria-pressed", "true")
    page.evaluate("document.activeElement.blur()")
    page.keyboard.press("F5")
    page.wait_for_function(ON)
    key(page, "l")
    page.mouse.move(400, 300)
    page.mouse.down()
    page.mouse.move(430, 320, steps=3)
    assert page.evaluate(DOT) == pytest.approx([430, 320], abs=1)
    page.mouse.up()
    key(page, "Escape")
    key(page, "Escape")
    page.wait_for_function(OFF)
    expect(hand).to_have_attribute("aria-pressed", "true")


# ---- the sizes and the motion -------------------------------------------------------------

@pytest.mark.parametrize("size", [(360, 640), (1280, 800), (1920, 1080)])
def test_the_bar_fits_the_screen(page, ui, size):
    _open(page, ui)
    page.set_viewport_size({"width": size[0], "height": size[1]})
    _enter(page)
    page.wait_for_timeout(200)
    box = page.locator("#e89-bar").bounding_box()
    assert box["x"] >= 0 and box["x"] + box["width"] <= size[0] and box["y"] + box["height"] <= size[1]
    hint = page.locator("#e81-hint").bounding_box()
    assert hint["y"] + hint["height"] <= box["y"], "the hint lies over the bar"


def test_no_motion_when_windows_asks_for_none(page, ui):
    page.emulate_media(reduced_motion="reduce")
    assert page.locator("#e89-dock").evaluate("(d) => getComputedStyle(d).transitionDuration") == "0s"


def test_the_guide_tells_the_bar():
    guide = (Path(__file__).resolve().parents[2] / "docs" / "guide.md").read_text(encoding="utf-8")
    part = guide.split("### Le mode « Présentation »", 1)[1].split("\n### ", 1)[0]
    for word in ("Pointeur laser", "Zoom avant", "Une page", "Deux pages côte à côte", "Quitter la présentation",
                 "Fond de la présentation", "Échap", "Surligneur", "Raturer", "Commenter", "Garder les annotations"):
        assert word in part, word

"""« Présentation » (F5), the two modes of its bar chosen by the user on 2026-12-27: « Présenter » (the hand,
nothing changes) and « Modifier » (the pencil, the tools). And what the user saw go wrong that day:

* the comments shown beside the page in the editor were not in the margins of the presentation: one
  setting serves both, kept with the other settings, whatever the tab and the start;
* the tool in use in the editor (« Corriger ») changed what the presentation shows: a paragraph open is
  written first, and no frame of a tool stays over the pages."""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest
from playwright.sync_api import expect

from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401 - autouse: never the real folder of the preferences
from test_e81_presentation import _enter
from test_e89_barre_presentation import OFF, ON, bar, in_the_window, key, press
from test_e89_annotations import ITEMS, wait_items
from test_marges_presentation import cards, check, open_with

HINT = "document.getElementById('e81-hint').textContent"
TOOLS_ON = "() => [...document.querySelectorAll('[id^=tool-][aria-pressed=true]')].map((b) => b.id)"
TEXTS = """async () => (await Editor.api('/api/selection/page/0')).words.map((w) => w[5]).join(' ')"""


def stored():
    path = Path(os.environ["EDITEUR_PDF_PREFERENCES"]).parent / "options.json"
    return json.loads(path.read_text(encoding="utf-8")).get("reglages", {}) if path.is_file() else {}


def names(page):
    return bar(page).locator("button:visible").evaluate_all("(b) => b.map((x) => x.getAttribute('aria-label'))")


def mode(page, name):
    expect(bar(page).get_by_role("button", name=name, exact=True)).to_have_attribute("aria-pressed", "true")
    other = "Modifier" if name == "Présenter" else "Présenter"
    expect(bar(page).get_by_role("button", name=other, exact=True)).to_have_attribute("aria-pressed", "false")


def at(page, x, y):
    """The screen point of (x, y), in points of page 1."""
    return page.evaluate("""([x, y]) => { const r = document.querySelector('#page-column > .page-slot').getBoundingClientRect(),
      z = Editor.state.zoom; return [r.left + x * z, r.top + y * z]; }""", [x, y])


def open_paragraph(page):
    page.locator("#btn-correct").click()
    page.wait_for_function("window.RichTextZone.mode() === 'paragraphe'")
    page.mouse.click(*at(page, 80, 111))   # « La systole est la contraction du coeur. »
    page.wait_for_function("window.RichTextZone.zone() !== null")


# ---- one setting for the comments -----------------------------------------------------------

@pytest.mark.parametrize("tool", ["btn-select", "btn-correct"])
def test_the_comments_shown_in_the_editor_are_shown_in_the_presentation(page, ui, tool):
    in_the_window(page)
    open_with(page, ui)
    page.locator("#btn-notes-show").click()
    cards(page, 3)
    page.locator("#" + tool).click()
    _enter(page)
    check(cards(page, 3))
    key(page, "v")
    expect(page.locator(".marge-card")).to_have_count(0)
    key(page, "Escape")
    page.wait_for_function(OFF)
    expect(page.locator(".marge-card")).to_have_count(0)
    expect(page.locator("#btn-notes-show")).to_have_attribute("aria-pressed", "false")


def test_the_comments_shown_in_the_presentation_stay_shown_in_the_editor(page, ui):
    in_the_window(page)
    open_with(page, ui)
    _enter(page)
    key(page, "v")
    cards(page, 3)
    key(page, "Escape")
    page.wait_for_function(OFF)
    cards(page, 3)
    expect(page.locator("#btn-notes-show")).to_have_attribute("aria-pressed", "true")
    assert page.evaluate("document.getElementById('viewer').scrollWidth <= document.getElementById('viewer').clientWidth + 1")


def test_the_choice_is_kept_from_a_start_to_the_next(make_page, make_server, ui):
    """Each start, each tab, has an address of its own: nothing the page keeps outlives it."""
    first = make_page(make_server())
    open_with(first, ui)
    first.locator("#btn-notes-show").click()
    cards(first, 3)
    first.wait_for_timeout(300)
    assert stored().get("commentaires_affiches") is True
    second = make_page(make_server())
    in_the_window(second)
    ui.wait_open(second, "cours.pdf", 2)   # both servers of the test hold one document
    cards(second, 3)
    _enter(second)
    cards(second, 3)


def test_quick_presses_end_on_the_last_one(page, ui):
    open_with(page, ui)
    page.evaluate("() => { for (let i = 0; i < 3; i++) document.getElementById('btn-notes-show').click(); }")
    seen = page.evaluate("""async () => { const out = new Set(); const end = performance.now() + 900;
      while (performance.now() < end) { out.add(document.getElementById('btn-notes-show').getAttribute('aria-pressed'));
        await new Promise(requestAnimationFrame); } return [...out]; }""")
    assert seen == ["true"], "the answers of the first writes changed the choice back"
    assert stored()["commentaires_affiches"] is True


# ---- the tool of the editor changes nothing in the presentation -------------------------------

TOOLS = ["btn-main", "tool-richtext-paragraph", "tool-richtext-line", "tool-textedit", "tool-ocr-fix"]


def test_the_presentation_is_the_same_whatever_the_tool_of_the_editor(page, ui):
    in_the_window(page)
    open_with(page, ui)
    page.locator("#btn-notes-show").click()
    cards(page, 3)

    def shot():
        page.keyboard.press("F5")
        page.wait_for_function(ON)
        x, y = at(page, 100, 110)
        page.mouse.move(x, y)
        page.mouse.move(x + 3, y + 1)
        page.wait_for_timeout(700)
        page.evaluate("document.getElementById('e81-hint').hidden = true")
        got = page.screenshot()
        key(page, "Escape")
        page.wait_for_function(OFF)
        return got

    want, different = shot(), []
    for tool in TOOLS:
        page.evaluate("(id) => document.getElementById(id).click()", tool)
        page.wait_for_timeout(400)
        page.mouse.move(*at(page, 100, 110))
        page.wait_for_timeout(300)
        if shot() != want:
            different.append(tool)
        page.evaluate("document.getElementById('btn-select').click()")
        page.wait_for_timeout(200)
    assert different == []


def test_a_paragraph_being_corrected_is_written_before_the_presentation(page, ui):
    in_the_window(page)
    open_with(page, ui)
    open_paragraph(page)
    page.keyboard.press("End")
    page.keyboard.type(" Fin.")
    page.keyboard.press("F5")
    page.wait_for_function(ON)
    expect(page.locator(".e07-zone, .e07-tag")).to_have_count(0)
    assert "coeur. Fin." in page.evaluate(TEXTS)
    key(page, "Escape")
    page.wait_for_function(OFF)
    page.wait_for_timeout(300)
    assert page.locator("dialog[open]").count() == 0, "the correction is no annotation of the presentation"
    assert page.evaluate(TOOLS_ON) == ["tool-richtext-paragraph"], "the tool of the editor is given back"


def test_a_paragraph_open_and_unchanged_is_only_closed(page, ui):
    in_the_window(page)
    open_with(page, ui)
    open_paragraph(page)
    revision = page.evaluate("Editor.state.doc.revision")
    page.keyboard.press("F5")
    page.wait_for_function(ON)
    expect(page.locator(".e07-zone, .e07-tag")).to_have_count(0)
    assert page.evaluate("Editor.state.doc.revision") == revision


def test_a_paragraph_that_cannot_be_written_keeps_the_editor(page, ui):
    open_with(page, ui)
    open_paragraph(page)
    page.keyboard.press("Control+a")
    page.keyboard.press("Delete")
    page.keyboard.press("F5")
    page.wait_for_timeout(700)
    assert not page.evaluate(ON.replace("() => ", ""))
    expect(page.locator(".e07-zone")).to_have_count(1)


def test_a_word_being_corrected_is_written_before_the_presentation(page, ui):
    in_the_window(page)
    open_with(page, ui)
    ui.open_task(page, "Corriger")
    page.locator("#tool-textedit").click()
    page.mouse.click(*at(page, 72, 111))   # « systole »
    field = page.locator("#textedit-input")
    expect(field).to_be_focused()
    field.fill("diastole")
    page.keyboard.press("F5")
    page.wait_for_function(ON)
    expect(page.locator(".word-frame:visible")).to_have_count(0)
    assert "diastole" in page.evaluate(TEXTS)


# ---- « Présenter » and « Modifier » ------------------------------------------------------------

LOOK = ["Présenter", "Modifier", "Zoom arrière", "Zoom avant", "Une page", "Deux pages côte à côte",
        "Afficher les commentaires", "Pointeur laser", "Quitter la présentation"]
EDIT = ["Présenter", "Modifier", "Zoom arrière", "Zoom avant", "Une page", "Deux pages côte à côte", "Remplir",
        "Corriger", "Surligneur", "Surligner en jaune", "Surligner en vert", "Surligner en rose", "Surligner en bleu", "Raturer",
        "Commenter", "Afficher les commentaires", "Quitter la présentation"]


def test_the_presentation_opens_to_be_looked_at_and_modifier_brings_the_tools(page, ui):
    in_the_window(page)
    open_with(page, ui)
    _enter(page)
    mode(page, "Présenter")
    assert names(page) == LOOK
    press(page, "Modifier")
    mode(page, "Modifier")
    expect(bar(page).get_by_role("button", name="Remplir", exact=True)).to_have_attribute("aria-pressed", "true")
    assert names(page) == EDIT
    press(page, "Présenter")
    mode(page, "Présenter")
    assert names(page) == LOOK
    assert page.evaluate("Editor.presentation.tool()") is None
    press(page, "Modifier")
    key(page, "Escape")
    mode(page, "Présenter")
    assert page.evaluate(ON.replace("() => ", "")), "the first Échap goes back to « Présenter »"
    press(page, "Modifier")
    press(page, "Quitter la présentation")
    page.wait_for_function(OFF)
    _enter(page)
    mode(page, "Présenter")


def test_the_view_stays_from_a_mode_to_the_other(page, ui):
    in_the_window(page)
    open_with(page, ui)
    page.locator("#btn-notes-show").click()
    _enter(page)
    before = cards(page, 3)
    press(page, "Modifier")
    assert cards(page, 3) == before
    press(page, "Présenter")
    assert cards(page, 3) == before


def test_the_keys_of_the_tools_go_to_their_mode(page, ui):
    in_the_window(page)
    open_with(page, ui)
    _enter(page)
    for letter, tool, name in [("s", "highlight", "Modifier"), ("l", "laser", "Présenter"), ("c", "comment", "Modifier"),
                               ("p", None, "Présenter"), ("m", "fill", "Modifier")]:
        key(page, letter)
        page.wait_for_function("(t) => Editor.presentation.tool() === t", arg=tool)
        mode(page, name)
    key(page, "Escape")
    mode(page, "Présenter")
    key(page, "r")
    key(page, "r")   # the tool put away: « Modifier » stays, the hand moves the page
    mode(page, "Modifier")
    assert page.evaluate("Editor.presentation.tool()") is None
    key(page, "Escape")
    mode(page, "Présenter")
    key(page, "Escape")
    page.wait_for_function(OFF)


def test_nothing_changes_a_comment_while_presenting(page, ui):
    in_the_window(page)
    open_with(page, ui)
    page.locator("#btn-notes-show").click()
    _enter(page)
    before, revision = cards(page, 3), page.evaluate("Editor.state.doc.revision")
    card = page.locator(".marge-card", has_text="Au bord droit")
    box = card.bounding_box()
    x, y = box["x"] + 60, box["y"] + 20
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x, y + 90, steps=5)
    page.mouse.up()
    assert "Modifier" in page.evaluate(HINT)
    card.dblclick()
    assert page.locator(".marge-edit").count() == 0
    card.click(button="right")
    assert not page.evaluate("!Editor.selection.menu.hidden")
    for name in ("F2", "Delete", "Alt+ArrowDown"):
        key(page, name)
    page.wait_for_timeout(700)
    assert page.evaluate("Editor.state.doc.revision") == revision
    assert cards(page, 3)["cards"]["Au bord droit"]["y"] == pytest.approx(before["cards"]["Au bord droit"]["y"], abs=1)
    press(page, "Modifier")
    card.dblclick()
    expect(page.locator(".marge-edit textarea")).to_be_focused()
    page.keyboard.type(" vu")
    press(page, "Présenter")   # what is being written is kept
    expect(page.locator(".marge-card", has_text="Au bord droit vu")).to_have_count(1)
    expect(page.locator(".marge-edit")).to_have_count(0)


def test_the_bar_holds_on_one_row_and_its_keys_skip_what_is_hidden(page, ui):
    in_the_window(page)
    open_with(page, ui)
    _enter(page)
    for width in (1280, 1024, 860):
        page.set_viewport_size({"width": width, "height": 720})
        page.wait_for_timeout(250)
        for name in ("Présenter", "Modifier"):
            press(page, name)
            assert page.locator("#e89-bar").bounding_box()["height"] < 60, (width, name)
    press(page, "Présenter")
    got = []
    for _ in LOOK:
        key(page, "Tab")
        got.append(page.evaluate("document.activeElement.getAttribute('aria-label')"))
    assert got == LOOK


def test_modifier_keeps_the_gestures_of_a_comment(page, ui):
    """« Remplir » is on as soon as « Modifier » is: a comment still opens by its bubble, and takes its keys
    and its menu; a click elsewhere on the page takes them away from it."""
    in_the_window(page)
    open_with(page, ui)
    _enter(page)
    press(page, "Modifier")
    page.wait_for_function("Editor.presentation.tool() === 'fill'")
    pin = page.locator(".annot-pin:not(.annot-margin)").first
    pin.click()
    chosen = page.locator(".marge-card.is-on")
    expect(chosen).to_contain_text("Au bord droit")
    assert page.locator(".remplir-text").count() == 0, "a click on a bubble wrote on the page"
    key(page, "F2")
    expect(page.locator(".marge-edit textarea")).to_be_focused()
    key(page, "Escape")
    pin.click(button="right")
    page.wait_for_function("!Editor.selection.menu.hidden")
    key(page, "Escape")
    page.mouse.click(*at(page, 200, 280))
    expect(page.locator(".remplir-text")).to_be_focused()
    expect(chosen).to_have_count(0)
    key(page, "Escape")
    count = len(page.evaluate(ITEMS))
    key(page, "Delete")
    page.wait_for_timeout(300)
    assert len(page.evaluate(ITEMS)) == count
    pin.click()
    key(page, "Delete")
    wait_items(page, count - 1)


def test_presenter_pressed_while_modifier_starts_holds(page, ui):
    in_the_window(page)
    open_with(page, ui)
    _enter(page)
    page.evaluate("""() => { const api = Editor.api; Editor.api = async (path, o) => {
      if (path === '/api/remplir/droits') await new Promise((r) => setTimeout(r, 500)); return api(path, o); }; }""")
    press(page, "Modifier")
    press(page, "Présenter")
    page.wait_for_timeout(900)
    mode(page, "Présenter")
    assert not page.evaluate("Editor.presentation.filler.on()")


def test_remplir_pressed_again_while_its_first_start_is_going_on(page, ui):
    """Defect seen once in the real window: « Modifier », then « Commenter » before « Remplir » is ready;
    « Remplir » asked again, before the first start ended, was ignored."""
    in_the_window(page)
    open_with(page, ui)
    _enter(page)
    page.evaluate("""() => { const api = Editor.api; Editor.api = async (path, o) => {
      if (path === '/api/remplir/droits') await new Promise((r) => setTimeout(r, 800)); return api(path, o); }; }""")
    press(page, "Modifier")
    press(page, "Commenter")
    key(page, "e")
    page.wait_for_function("Editor.presentation.tool() === 'fill'", timeout=4000)
    page.wait_for_timeout(1000)   # the end of the first start changes nothing
    assert page.evaluate("Editor.presentation.tool()") == "fill" and page.evaluate("Editor.presentation.filler.on()")

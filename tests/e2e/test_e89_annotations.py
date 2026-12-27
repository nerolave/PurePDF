"""Step 89, recette point 6 (and 7 for its tools) in Chromium: highlight, strike out and comment
during the presentation, with the annotations of step 88, then « Garder les annotations ? »."""

from __future__ import annotations

import pymupdf
import pytest
from playwright.sync_api import expect

from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401 - autouse: never the real folder of the preferences
from test_e71_glisser_au_doigt import finger_page  # noqa: F401
from test_e72_pincer import pinch, touches
from test_e81_presentation import _enter, _state
from test_e89_barre_presentation import OFF, ON, bar, in_the_window, key, press
from fixtures.e88_pdfs import foreign_pdf, lesson_pdf

ITEMS = "async () => (await Editor.api('/api/annoter/list')).items"
# the middle of the words i to j of a page, on the screen
WORDS = """async ([page, i, j]) => {
  const d = await Editor.api('/api/selection/page/' + page);
  const r = document.querySelectorAll('#page-column > .page-slot')[page].getBoundingClientRect(), z = Editor.state.zoom;
  return [i, j].map((k) => { const [x, y, w, h, a] = d.words[k], t = a * Math.PI / 180;
    return [r.left + z * (x + Math.cos(t) * w / 2 - Math.sin(t) * h / 2), r.top + z * (y + Math.sin(t) * w / 2 + Math.cos(t) * h / 2)]; });
}"""


def start(page, ui, data=None, pages=2, name="cours.pdf"):
    ui.open_bytes(page, name, data or lesson_pdf(pages))
    ui.wait_open(page, name, pages)
    _enter(page)


def spots(page, i, j, n=0):
    return page.evaluate(WORDS, [n, i, j])


def drag(page, i, j, n=0):
    (x0, y0), (x1, y1) = spots(page, i, j, n)
    page.mouse.move(x0, y0)
    page.mouse.down()
    page.mouse.move((x0 + x1) / 2, (y0 + y1) / 2, steps=4)
    page.mouse.move(x1, y1, steps=4)
    page.mouse.up()


def wait_items(page, count):
    # asked again from here: wait_for_function takes the promise of an async function for true
    for _ in range(50):
        items = page.evaluate(ITEMS)
        if len(items) == count:
            page.wait_for_function("() => !document.querySelector('.e89-pick')")
            return items
        page.wait_for_timeout(100)
    raise AssertionError(f"{len(items)} annotations, {count} expected")


def leave(page):
    if page.evaluate("Editor.presentation.tool()"):
        key(page, "Escape")
    key(page, "Escape")
    page.wait_for_function(OFF)


def question(page):
    return page.get_by_role("dialog", name="Garder les annotations")


# words of lesson_pdf: 0 Page, 1 n, 2 Le 3 ventricule 4 gauche 5 envoie 6 le 7 sang 8 dans 9 l'aorte.
# 10 La 11 systole 12 est ...

def test_a_drag_highlights_whole_words_in_the_colour_chosen(page, ui):
    start(page, ui)
    view = _state(page)
    press(page, "Modifier")
    press(page, "Surligneur")
    assert page.evaluate("Editor.presentation.tool()") == "highlight"
    expect(bar(page).get_by_role("button", name="Surligner en jaune")).to_have_attribute("aria-pressed", "true")
    (x0, y0), (x1, y1) = spots(page, 3, 5)
    page.mouse.move(x0, y0)
    page.mouse.down()
    page.mouse.move(x1, y1, steps=5)
    assert page.locator(".e89-pick i").count() == 3, "the words taken do not show during the drag"
    page.mouse.up()
    item, = wait_items(page, 1)
    assert (item["kind"], item["tone"], item["page"]) == ("highlight", "yellow", 0)
    assert item["excerpt"] == "ventricule gauche envoie"
    press(page, "Surligner en vert")
    drag(page, 7, 3)   # from the right to the left too
    assert [i["tone"] for i in wait_items(page, 2)].count("green") == 1
    now = _state(page)
    assert (now["zoom"], now["top"]) == (view["zoom"], view["top"]), "a mark moved the view"
    assert page.evaluate(ON)


def test_a_colour_takes_the_highlighter_and_a_click_marks_one_word(page, ui):
    start(page, ui)
    press(page, "Modifier")
    press(page, "Surligner en rose")
    assert page.evaluate("Editor.presentation.tool()") == "highlight"
    (x, y), _ = spots(page, 11, 11)
    page.mouse.click(x, y)
    item, = wait_items(page, 1)
    assert (item["excerpt"], item["tone"]) == ("systole", "pink")


@pytest.mark.parametrize("rotation", [0, 90])
def test_strike_out_by_its_key_on_a_turned_page_too(page, ui, rotation):
    start(page, ui, lesson_pdf(2, rotation))
    key(page, "r")
    drag(page, 11, 12)
    item, = wait_items(page, 1)
    assert (item["kind"], item["excerpt"]) == ("strikeout", "systole est")


def test_a_passage_over_two_pages(page, ui):
    start(page, ui)
    key(page, "2")   # both on the screen
    key(page, "s")
    (x0, y0), _ = spots(page, 11, 11, 0)
    (x1, y1), _ = spots(page, 3, 3, 1)
    page.mouse.move(x0, y0)
    page.mouse.down()
    page.mouse.move(x1, y1, steps=6)
    page.mouse.up()
    first, second = wait_items(page, 2)
    assert first["page"] == 0 and first["excerpt"].startswith("systole est")
    assert second["page"] == 1 and second["excerpt"].endswith("Le ventricule")


def test_off_the_text_nothing_is_marked_and_it_is_said(page, ui):
    start(page, ui)
    key(page, "s")
    box = page.locator(".page-slot").first.bounding_box()
    page.mouse.click(box["x"] + box["width"] - 20, box["y"] + 20)
    expect(page.locator("#e81-hint")).to_have_text("Aucun texte à cet endroit")
    assert page.evaluate(ITEMS) == []
    leave(page)
    page.wait_for_timeout(300)
    expect(question(page)).to_be_hidden()


def test_a_comment_at_a_point_and_on_a_passage(page, ui):
    start(page, ui)
    key(page, "c")
    box = page.locator(".page-slot").first.bounding_box()
    x, y = box["x"] + box["width"] * 0.8, box["y"] + 60
    page.mouse.click(x, y)
    dialog = page.get_by_role("dialog", name="Commentaire")
    expect(dialog).to_be_visible()
    expect(dialog.get_by_role("button", name="Ajouter")).to_be_disabled()
    page.keyboard.type("Revoir 1 et 2, Le sol")   # the keys of the mode write here
    assert dialog.get_by_role("textbox").input_value() == "Revoir 1 et 2, Le sol"
    page.keyboard.press("Control+Enter")
    note, = wait_items(page, 1)
    assert (note["kind"], note["text"]) == ("note", "Revoir 1 et 2, Le sol")
    zoom = page.evaluate("Editor.state.zoom")
    assert note["rect"][0] == pytest.approx((x - box["x"]) / zoom, abs=20)
    drag(page, 3, 4)
    dialog.get_by_role("textbox").fill("Lequel ?")
    dialog.get_by_role("button", name="Ajouter").click()
    items = wait_items(page, 2)
    assert [i["excerpt"] for i in items if i["kind"] == "highlight" and i["text"] == "Lequel ?"] == ["ventricule gauche"]
    # Échap in the question leaves the question only
    page.mouse.click(x, y + 100)
    expect(dialog).to_be_visible()
    page.keyboard.press("Escape")
    expect(dialog).to_be_hidden()
    assert page.evaluate(ON) and page.evaluate("Editor.presentation.tool()") == "comment"
    assert len(page.evaluate(ITEMS)) == 2


def test_escape_drops_the_gesture_and_the_tool_then_the_mode(page, ui):
    start(page, ui)
    key(page, "s")
    (x0, y0), (x1, y1) = spots(page, 3, 5)
    page.mouse.move(x0, y0)
    page.mouse.down()
    page.mouse.move(x1, y1, steps=4)
    key(page, "Escape")
    assert page.locator(".e89-pick").count() == 0
    page.mouse.up()
    assert page.evaluate(ON) and page.evaluate("Editor.presentation.tool()") is None
    key(page, "Escape")
    page.wait_for_function(OFF)
    assert page.evaluate(ITEMS) == []


def test_ctrl_z_takes_back_the_last_mark_and_only_those_of_the_presentation(page, ui):
    start(page, ui, foreign_pdf())
    before = page.evaluate(ITEMS)
    key(page, "s")
    drag(page, 11, 12)
    wait_items(page, len(before) + 1)
    key(page, "Control+z")
    assert [i["id"] for i in wait_items(page, len(before))] == [i["id"] for i in before]
    key(page, "Control+z")
    page.wait_for_timeout(300)
    assert len(page.evaluate(ITEMS)) == len(before)
    leave(page)
    page.wait_for_timeout(300)
    expect(question(page)).to_be_hidden()


def test_no_at_the_end_removes_the_new_ones_and_them_only(page, ui):
    start(page, ui, foreign_pdf())
    before = page.evaluate(ITEMS)
    expect(page.locator("#doc-modified")).to_be_hidden()
    key(page, "s")
    drag(page, 11, 12)
    wait_items(page, len(before) + 1)
    key(page, "r")
    drag(page, 6, 7)
    wait_items(page, len(before) + 2)
    leave(page)
    expect(question(page)).to_contain_text("2 annotations")
    question(page).get_by_role("button", name="Non").click()
    expect(question(page)).to_be_hidden()
    assert wait_items(page, len(before)) == before
    page.wait_for_function("() => !Editor.state.doc.modified")


@pytest.mark.parametrize("by", ["Oui", "Escape"])
def test_yes_or_escape_keeps_them_and_the_next_presentation_asks_nothing(page, ui, by):
    start(page, ui)
    key(page, "s")
    drag(page, 3, 4)
    wait_items(page, 1)
    press(page, "Quitter la présentation")
    page.wait_for_function(OFF)
    expect(question(page)).to_contain_text("une annotation")
    if by == "Oui":
        question(page).get_by_role("button", name="Oui").click()
    else:
        page.keyboard.press("Escape")
    expect(question(page)).to_be_hidden()
    assert len(page.evaluate(ITEMS)) == 1
    _enter(page)
    leave(page)
    page.wait_for_timeout(300)
    expect(question(page)).to_be_hidden()
    assert len(page.evaluate(ITEMS)) == 1


def test_the_keyboard_alone_marks_a_passage(page, ui):
    start(page, ui)
    key(page, "Alt+ArrowRight")   # no tool: nothing chosen, Entrée turns the page
    assert page.locator(".e89-pick").count() == 0
    key(page, "s")
    key(page, "Alt+ArrowDown")    # the first word: « Page »
    key(page, "Alt+ArrowDown")    # the first word of the next line: « Le »
    key(page, "Alt+ArrowRight")
    key(page, "Alt+Shift+ArrowRight")
    expect(page.locator("#e89-said")).to_have_text("ventricule gauche")
    assert page.locator(".e89-pick i").count() == 2
    key(page, "Enter")
    item, = wait_items(page, 1)
    assert (item["excerpt"], item["tone"], item["page"]) == ("ventricule gauche", "yellow", 0)
    assert page.locator("#e89-where").inner_text() == "1 / 2"
    key(page, "Enter")            # nothing chosen any more: the next page
    assert page.locator("#e89-where").inner_text() == "2 / 2"
    key(page, "c")
    key(page, "Alt+ArrowLeft")
    key(page, "Enter")
    page.get_by_role("dialog", name="Commentaire").get_by_role("textbox").fill("Vu")
    page.keyboard.press("Control+Enter")
    assert [(i["page"], i["text"], i["excerpt"]) for i in wait_items(page, 2)][1] == (1, "Vu", "Page")


def test_a_tool_pressed_by_the_keyboard_then_marks_by_the_keyboard(page, ui):
    start(page, ui)
    press(page, "Modifier")
    for _ in range(8):
        key(page, "Tab")
    expect(bar(page).get_by_role("button", name="Surligneur")).to_be_focused()
    key(page, "Enter")
    key(page, "Alt+ArrowRight")
    key(page, "Enter")            # marks the word, does not press the button again
    item, = wait_items(page, 1)
    assert item["excerpt"] == "Page"
    assert page.evaluate("Editor.presentation.tool()") == "highlight"


def test_leaving_at_once_after_a_mark_still_asks(page, ui):
    start(page, ui)
    key(page, "s")
    drag(page, 3, 4)
    page.keyboard.press("Escape")
    page.keyboard.press("Escape")
    expect(question(page)).to_be_visible()
    question(page).get_by_role("button", name="Non").click()
    wait_items(page, 0)


def test_a_pdf_that_forbids_annotations_says_so(page, ui):
    data = lesson_pdf(2, encryption=pymupdf.PDF_ENCRYPT_AES_256, owner_pw="maitre", user_pw="",
                      permissions=pymupdf.PDF_PERM_PRINT)
    start(page, ui, data)
    key(page, "s")
    drag(page, 3, 4)
    expect(page.locator("#e81-hint")).to_contain_text("interdisent les annotations")
    expect(page.locator(".e89-pick")).to_have_count(0)
    leave(page)
    page.wait_for_timeout(300)
    expect(question(page)).to_be_hidden()


def test_the_whole_bar_holds_on_one_line_of_a_tablet(finger_page, ui):  # noqa: F811
    page = finger_page
    in_the_window(page)
    page.set_viewport_size({"width": 768, "height": 1024})
    start(page, ui)
    assert page.locator("#e89-bar").bounding_box()["height"] < 70


def test_a_finger_highlights_without_scrolling_and_two_fingers_mark_nothing(finger_page, ui):  # noqa: F811
    page = finger_page
    in_the_window(page)
    start(page, ui)
    press(page, "Modifier")
    box = bar(page).get_by_role("button", name="Surligneur").bounding_box()
    page.touchscreen.tap(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    page.wait_for_function("Editor.presentation.tool() === 'highlight'")
    top = _state(page)["top"]
    (x0, y0), (x1, y1) = spots(page, 3, 5)
    touches(page, "touchStart", [(x0, y0)])
    for k in range(1, 9):
        touches(page, "touchMove", [(x0 + (x1 - x0) * k / 8, y0 + (y1 - y0) * k / 8)])
        page.wait_for_timeout(16)
    touches(page, "touchEnd", [])
    item, = wait_items(page, 1)
    assert item["excerpt"] == "ventricule gauche envoie"
    assert _state(page)["top"] == top
    zoom = page.evaluate("Editor.state.zoom")
    pinch(page, (400, 300), 100, 200)
    page.wait_for_timeout(300)
    assert page.evaluate("Editor.state.zoom") > zoom
    assert len(page.evaluate(ITEMS)) == 1

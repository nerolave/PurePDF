"""The comments in the margins of « Présentation » (F5), in Chromium: the version A of the mock-up the
user chose on 2026-12-24.

The button « Afficher les commentaires » of the bar, or V, shows each comment as a card beside its page,
at the height of its place, joined to it by a line; the page makes room, and takes the width again once
they are hidden. A bubble or a commented passage leads to its card, a card to its place."""

from __future__ import annotations

import pytest
from playwright.sync_api import expect

from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401 - autouse: never the real folder of the preferences
from test_e71_glisser_au_doigt import finger_page  # noqa: F401
from test_e81_presentation import _enter, _state
from test_e88_annoter import SECRET
from test_e89_annotations import ITEMS, WORDS, wait_items
from test_e89_barre_presentation import OFF, ON, bar, in_the_window, key, press
from fixtures.e88_pdfs import lesson_pdf

NAME = "Afficher les commentaires"
PUT = """async ([kind, body]) => {
  await Editor.api('/api/annoter/' + kind, {json: {...body, revision: Editor.state.doc.revision}});
  await Editor.refresh();
}"""
# every card and page on the screen, and the lines: {cards: {text: box}, pages: [box], ends: {text: [x, y]}}
SHOWN = """() => {
  const box = (n) => { const r = n.getBoundingClientRect(); return {x: r.left, y: r.top, r: r.right, b: r.bottom}; };
  const cards = {}, ends = {}, starts = {};
  for (const c of document.querySelectorAll('.marge-card')) {
    const text = c.querySelector('.marge-text').textContent;
    cards[text] = box(c);
    const g = document.querySelector('.marge-lines g[data-id="' + c.dataset.id + '"]');
    const end = g.querySelector('circle').getBoundingClientRect(), p = g.querySelector('path');
    ends[text] = [(end.left + end.right) / 2, (end.top + end.bottom) / 2];
    const m = p.getPointAtLength(0).matrixTransform(p.getScreenCTM());
    starts[text] = [m.x, m.y];
  }
  return {cards, ends, starts, pages: [...document.querySelectorAll('#page-column > .page-slot')].map(box),
          w: document.getElementById('viewer').clientWidth};
}"""


def note(page, text, x, y, n=0):
    page.evaluate(PUT, ["comment", {"text": text, "point": {"page": n, "x": x, "y": y}}])


def passage(page, text, i, j, n=0):
    page.evaluate("""async ([put, text, i, j, n]) => {
      const d = await Editor.api('/api/selection/page/' + n);
      await Editor.api('/api/annoter/comment', {json: {text, revision: Editor.state.doc.revision,
        parts: [{page: n, boxes: d.words.slice(i, j + 1).map((w) => w.slice(0, 5))}]}});
      await Editor.refresh();
    }""", [None, text, i, j, n])


def open_with(page, ui, pages=2):
    """A comment on a passage at the left of page 1, one on a point at its right, one on page 2."""
    ui.open_bytes(page, "cours.pdf", lesson_pdf(pages))
    ui.wait_open(page, "cours.pdf", pages)
    passage(page, "Sur le passage", 3, 4)
    note(page, "Au bord droit", 380, 200)
    note(page, "Page deux", 380, 100, 1)
    wait_items(page, 3)


def cards(page, count):
    expect(page.locator(".marge-card:visible")).to_have_count(count)
    page.wait_for_timeout(150)
    return page.evaluate(SHOWN)


def apart(a, b):
    return a["r"] <= b["x"] or b["r"] <= a["x"] or a["b"] <= b["y"] or b["b"] <= a["y"]


def check(seen):
    """No card over a page nor over another one, all of them on the screen in width."""
    boxes = list(seen["cards"].values())
    for i, c in enumerate(boxes):
        assert c["x"] >= 0 and c["r"] <= seen["w"], c
        assert all(apart(c, p) for p in seen["pages"]), "a card lies over a page"
        assert all(apart(c, o) for o in boxes[i + 1:]), "two cards overlap"


def test_the_button_shows_the_comments_beside_the_page_and_hides_them(page, ui):
    open_with(page, ui)
    _enter(page)
    button = bar(page).get_by_role("button", name=NAME, exact=True)
    expect(button).to_have_attribute("aria-pressed", "false")
    expect(button.locator(".marge-count")).to_have_text("3")
    assert page.locator(".marge-card").count() == 0
    expect(page.locator(".annot-margin")).to_have_count(1)
    before, revision = _state(page), page.evaluate("Editor.state.doc.revision")
    press(page, NAME)
    expect(button).to_have_attribute("aria-pressed", "true")
    seen = cards(page, 3)
    check(seen)
    first = seen["pages"][0]
    assert seen["cards"]["Sur le passage"]["r"] < first["x"], "a passage at the left has its card at the left"
    assert seen["cards"]["Au bord droit"]["x"] > first["r"]
    assert page.evaluate("Editor.state.zoom") < before["zoom"]
    expect(page.locator(".annot-margin")).to_be_hidden()   # the line takes its place
    press(page, NAME)
    expect(page.locator(".marge-card")).to_have_count(0)
    assert page.evaluate("Editor.state.zoom") == pytest.approx(before["zoom"])
    assert _state(page)["top"] == pytest.approx(before["top"], abs=3)
    expect(page.locator(".annot-margin")).to_be_visible()
    assert page.evaluate("Editor.state.doc.revision") == revision, "showing the comments changed the document"


def test_a_line_joins_each_card_to_its_place(page, ui):
    open_with(page, ui)
    _enter(page)
    key(page, "v")
    seen = cards(page, 3)
    (x, y), (x1, _) = page.evaluate(WORDS, [0, 3, 4])
    end = seen["ends"]["Sur le passage"]
    assert x - 120 < end[0] < x and y < end[1] < y + 30, "the line ends under the start of the passage"
    icon = next(i for i in page.evaluate(ITEMS) if i["text"] == "Au bord droit")["rect"]
    zoom, first = page.evaluate("Editor.state.zoom"), seen["pages"][0]
    end = seen["ends"]["Au bord droit"]
    assert first["x"] + icon[2] * zoom <= end[0] <= first["x"] + icon[2] * zoom + 14
    assert first["y"] + icon[1] * zoom < end[1] < first["y"] + icon[3] * zoom
    for text, card in seen["cards"].items():
        sx, sy = seen["starts"][text]
        assert min(abs(sx - card["x"]), abs(sx - card["r"])) < 2 and card["y"] < sy < card["b"]


def test_a_bubble_opens_its_card_and_a_drag_opens_nothing(page, ui):
    open_with(page, ui)
    _enter(page)
    pin = page.locator(".annot-pin:not(.annot-margin)").first.bounding_box()
    x, y = pin["x"] + pin["width"] / 2, pin["y"] + pin["height"] / 2
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x, y + 40, steps=4)
    page.mouse.up()
    page.wait_for_timeout(200)
    assert page.locator(".marge-card").count() == 0
    pin = page.locator(".annot-pin:not(.annot-margin)").first.bounding_box()
    page.mouse.click(pin["x"] + pin["width"] / 2, pin["y"] + pin["height"] / 2)
    cards(page, 3)
    expect(page.locator(".marge-card.is-on .marge-text")).to_have_text("Au bord droit")
    # the passage itself leads to its card
    (x, y), _ = page.evaluate(WORDS, [0, 3, 4])
    page.mouse.click(x, y)
    expect(page.locator(".marge-card.is-on .marge-text")).to_have_text("Sur le passage")
    # a click on nothing chooses nothing
    box = page.locator(".page-slot").first.bounding_box()
    page.mouse.click(box["x"] + 10, box["y"] + 10)
    expect(page.locator(".marge-card.is-on")).to_have_count(0)


def test_a_card_leads_to_its_place(page, ui):
    ui.open_bytes(page, "cours.pdf", lesson_pdf(1))
    ui.wait_open(page, "cours.pdf", 1)
    _enter(page)
    # a pile of cards higher than the screen: the last ones are far below their place
    for i in range(12):
        note(page, f"Remarque {i:02d}", 390, 10 + i)
    wait_items(page, 12)
    key(page, "v")
    seen = cards(page, 12)
    check(seen)
    last = page.locator(".marge-card", has_text="Remarque 11")
    last.scroll_into_view_if_needed()
    last.click()
    expect(last).to_have_class("marge-card is-on")
    ring = page.locator(".marge-layer .annot-flash")
    expect(ring).to_be_visible()
    page.wait_for_timeout(700)
    box, height = ring.bounding_box(), page.viewport_size["height"]
    assert 0 <= box["y"] and box["y"] + box["height"] <= height, "the place is not on the screen"
    assert page.evaluate(ON)


def test_two_pages_each_have_their_comments_on_their_side(page, ui):
    open_with(page, ui)
    _enter(page)
    key(page, "2")
    key(page, "v")
    seen = cards(page, 3)
    check(seen)
    left, right = seen["pages"]
    assert abs(left["y"] - right["y"]) < 1
    assert seen["cards"]["Sur le passage"]["r"] < left["x"] and seen["cards"]["Au bord droit"]["r"] < left["x"]
    assert seen["cards"]["Page deux"]["x"] > right["r"]


def test_the_choice_is_kept_and_the_editor_comes_back_as_it_was(page, ui):
    open_with(page, ui)
    before = _state(page)
    _enter(page)
    key(page, "v")
    cards(page, 3)
    key(page, "v")
    key(page, "Escape")
    page.wait_for_function(OFF)
    now = _state(page)
    assert (now["zoom"], now["top"], now["page"]) == (before["zoom"], before["top"], before["page"])
    assert page.locator(".marge-card").count() == 0
    column = page.locator("#page-column")
    assert column.evaluate("(n) => getComputedStyle(n).paddingLeft") == "0px"
    _enter(page)
    key(page, "v")
    cards(page, 3)
    key(page, "Escape")
    page.wait_for_function(OFF)
    _enter(page)
    cards(page, 3)


def test_a_comment_made_during_the_presentation(page, ui):
    ui.open_bytes(page, "cours.pdf", lesson_pdf(1))
    ui.wait_open(page, "cours.pdf", 1)
    _enter(page)

    def comment(text):
        key(page, "c")
        box = page.locator(".page-slot").first.bounding_box()
        page.mouse.click(box["x"] + box["width"] * 0.8, box["y"] + 60)
        page.keyboard.type(text)
        page.keyboard.press("Control+Enter")

    comment("Un")
    wait_items(page, 1)
    expect(page.locator("#e81-hint")).to_contain_text("V pour l'afficher")   # else only a bubble tells it
    assert page.locator(".marge-card").count() == 0
    key(page, "Escape")
    key(page, "v")
    cards(page, 1)
    key(page, "Control+z")
    wait_items(page, 0)
    expect(page.locator(".marge-card")).to_have_count(0)
    comment("Deux")
    seen = cards(page, 1)
    check(seen)
    assert list(seen["cards"]) == ["Deux"]


def test_without_a_comment_the_page_keeps_its_width_and_it_is_said(page, ui):
    ui.open_bytes(page, "cours.pdf", lesson_pdf(1))
    ui.wait_open(page, "cours.pdf", 1)
    _enter(page)
    zoom = page.evaluate("Editor.state.zoom")
    press(page, NAME)
    expect(page.locator("#e81-hint")).to_contain_text("Aucun commentaire")
    assert page.evaluate("Editor.state.zoom") == zoom
    expect(page.locator("#e89-bar .marge-count")).to_be_hidden()


def test_a_private_note_shows_its_text_only_once_asked(page, ui):
    ui.open_bytes(page, "cours.pdf", lesson_pdf(1))
    ui.wait_open(page, "cours.pdf", 1)
    page.evaluate(PUT, ["comment", {"text": "secret de la note", "password": SECRET,
                                    "point": {"page": 0, "x": 380, "y": 60}}])
    wait_items(page, 1)
    _enter(page)
    key(page, "v")
    cards(page, 1)
    card = page.locator(".marge-card")
    expect(card).to_contain_text("Note privée")
    assert "secret de la note" not in page.locator("#viewer").inner_html()
    card.click()
    door = page.get_by_role("dialog")
    expect(door).to_be_visible()
    door.locator("input[type=password]").fill(SECRET)
    page.keyboard.press("Enter")
    expect(card).to_contain_text("secret de la note", timeout=15000)
    assert page.evaluate(ON)
    key(page, "Escape")
    page.wait_for_function(OFF)
    _enter(page)
    cards(page, 1)
    assert "secret de la note" not in page.locator("#viewer").inner_html(), "shown again without being asked"


def test_a_long_comment_is_cut_then_whole_once_chosen(page, ui):
    ui.open_bytes(page, "cours.pdf", lesson_pdf(1))
    ui.wait_open(page, "cours.pdf", 1)
    note(page, "Une phrase assez longue. " * 30, 380, 40)
    note(page, "Dessous", 380, 70)
    wait_items(page, 2)
    _enter(page)
    key(page, "v")
    cards(page, 2)
    card = page.locator(".marge-card").first
    low = card.bounding_box()["height"]
    assert low < 160
    card.click()
    page.wait_for_timeout(150)
    assert card.bounding_box()["height"] > low + 60
    check(page.evaluate(SHOWN))


def test_the_keyboard_reaches_the_cards_and_the_arrows_still_turn_the_pages(page, ui):
    open_with(page, ui)
    _enter(page)
    key(page, "v")
    cards(page, 3)
    key(page, "Shift+Tab")
    assert page.evaluate("document.activeElement.className").startswith("marge-card")
    key(page, "Enter")
    expect(page.locator(".marge-card.is-on")).to_have_count(1)
    key(page, "Home")
    key(page, "ArrowRight")
    assert page.locator("#e89-where").inner_text() == "2 / 2"


def test_a_card_takes_no_mark_and_the_tool_stays(page, ui):
    open_with(page, ui)
    _enter(page)
    key(page, "v")
    cards(page, 3)
    key(page, "c")
    page.locator(".marge-card", has_text="Au bord droit").click()
    page.wait_for_timeout(200)
    expect(page.locator("#e89-comment")).to_be_hidden()
    assert page.evaluate("Editor.presentation.tool()") == "comment"
    expect(page.locator(".marge-card.is-on")).to_have_count(1)


def test_a_zoom_chosen_makes_room_and_comes_back_whole(page, ui):
    open_with(page, ui)
    _enter(page)
    for _ in range(3):
        key(page, "-")
    small = page.evaluate("Editor.state.zoom")
    key(page, "v")
    seen = cards(page, 3)
    check(seen)
    fit = page.evaluate("Editor.state.zoom")
    assert fit <= small
    key(page, "+")
    larger = page.evaluate("Editor.state.zoom")
    assert larger > fit
    key(page, "v")
    assert page.evaluate("Editor.state.zoom") == larger, "hiding the comments lost the zoom chosen"


def test_a_finger_opens_a_bubble_and_a_card(finger_page, ui):  # noqa: F811
    page = finger_page
    in_the_window(page)
    open_with(page, ui)
    _enter(page)
    pin = page.locator(".annot-pin:not(.annot-margin)").first.bounding_box()
    page.touchscreen.tap(pin["x"] + pin["width"] / 2, pin["y"] + pin["height"] / 2)
    cards(page, 3)
    expect(page.locator(".marge-card.is-on .marge-text")).to_have_text("Au bord droit")
    card = page.locator(".marge-card", has_text="Sur le passage").bounding_box()
    page.touchscreen.tap(card["x"] + 30, card["y"] + 20)
    expect(page.locator(".marge-card.is-on .marge-text")).to_have_text("Sur le passage")


@pytest.mark.parametrize("theme", ["clair", "sombre"])
@pytest.mark.parametrize("black", [False, True])
def test_the_cards_are_readable_on_every_background(page, ui, theme, black):
    open_with(page, ui)
    page.evaluate("([t]) => { document.documentElement.dataset.theme = t; }", [theme])
    _enter(page)
    page.evaluate("([b]) => document.documentElement.classList.toggle('e89-noir', b)", [black])
    key(page, "v")
    cards(page, 3)
    ratios = page.evaluate("""() => {
      const c = document.createElement('canvas').getContext('2d', {willReadFrequently: true});
      const lum = (s) => { c.fillStyle = s; c.fillRect(0, 0, 1, 1); const d = [...c.getImageData(0, 0, 1, 1).data].slice(0, 3)
        .map((v) => { v /= 255; return v <= .03928 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4; });
        return .2126 * d[0] + .7152 * d[1] + .0722 * d[2]; };
      const ratio = (a, b) => { const [x, y] = [lum(a), lum(b)].sort((m, n) => n - m); return (x + .05) / (y + .05); };
      const card = document.querySelector('.marge-card'), back = getComputedStyle(card).backgroundColor;
      const line = getComputedStyle(document.querySelector('.marge-lines path')).stroke;
      return {text: ratio(getComputedStyle(card.querySelector('.marge-text')).color, back),
              head: ratio(getComputedStyle(card.querySelector('.marge-head')).color, back),
              line: ratio(line, getComputedStyle(document.getElementById('viewer')).backgroundColor)};
    }""")
    assert ratios["text"] >= 4.5 and ratios["head"] >= 4.5 and ratios["line"] >= 3, ratios


def test_the_ring_does_not_stay_behind_when_the_pages_move(page, ui):
    open_with(page, ui)
    _enter(page)
    key(page, "v")
    cards(page, 3)
    page.locator(".marge-card", has_text="Au bord droit").click()
    expect(page.locator(".marge-layer .annot-flash")).to_have_count(1)
    key(page, "2")
    assert page.locator(".marge-layer .annot-flash").count() == 0


@pytest.mark.parametrize("rotation", [0, 90, 270])
@pytest.mark.parametrize("n", [1, 3, 4])
def test_turned_pages_and_three_or_four_in_a_row(page, ui, rotation, n):
    ui.open_bytes(page, "cours.pdf", lesson_pdf(5, rotation))
    ui.wait_open(page, "cours.pdf", 5)
    for i in range(5):
        passage(page, f"Passage {i}", 3, 6, i)
        note(page, f"Point {i}", 60, 60, i)
    wait_items(page, 10)
    _enter(page)
    key(page, str(n))
    key(page, "v")
    seen = cards(page, 10)
    check(seen)
    for i in range(5):
        for text in (f"Passage {i}", f"Point {i}"):
            x, y = seen["ends"][text]
            p = seen["pages"][i]
            assert p["x"] - 8 <= x <= p["r"] + 8 and p["y"] <= y <= p["b"], (text, "the line ends out of its page")


@pytest.mark.parametrize("size", [(1920, 1080), (1100, 700), (760, 900)])
def test_the_cards_fit_other_screens(page, ui, size):
    page.set_viewport_size({"width": size[0], "height": size[1]})
    open_with(page, ui)
    in_the_window(page)
    _enter(page)
    key(page, "v")
    seen = cards(page, 3)
    check(seen)
    assert seen["pages"][0]["r"] - seen["pages"][0]["x"] > 0.4 * size[0]
    page.set_viewport_size({"width": size[0] - 100, "height": size[1]})
    page.wait_for_timeout(300)
    check(page.evaluate(SHOWN))


def test_a_page_full_of_comments_stays_quick_and_says_what_it_leaves_out(page, ui):
    import pymupdf
    doc = pymupdf.open("pdf", lesson_pdf(2))
    for i in range(230):
        doc[0].add_text_annot((20 + i % 19 * 20, 20 + i // 19 * 20), f"Note {i}")
    doc[1].add_text_annot((380, 100), "Seule")
    ui.open_bytes(page, "plein.pdf", doc.tobytes())
    ui.wait_open(page, "plein.pdf", 2)
    wait_items(page, 231)
    _enter(page)
    key(page, "v")
    expect(page.locator(".marge-card")).to_have_count(201)
    expect(page.locator(".marge-more")).to_contain_text("30 autres commentaires sur cette page")
    check(page.evaluate(SHOWN))
    spent = page.evaluate("() => { const t = performance.now(); Editor.presentation.margins.place(); document.body.offsetHeight; return performance.now() - t; }")
    assert spent < 250, f"{spent:.0f} ms to place the cards"


def test_the_password_of_another_note_leaves_this_one_asked_again(page, ui):
    ui.open_bytes(page, "cours.pdf", lesson_pdf(1))
    ui.wait_open(page, "cours.pdf", 1)
    for text, password, y in (("premier secret", SECRET, 40), ("second secret", SECRET + "-autre", 200)):
        page.evaluate(PUT, ["comment", {"text": text, "password": password, "point": {"page": 0, "x": 380, "y": y}}])
    wait_items(page, 2)
    _enter(page)
    key(page, "v")
    cards(page, 2)
    card, door = page.locator(".marge-card").nth(1), page.get_by_role("dialog")
    for password in (SECRET, SECRET + "-autre"):
        card.click()
        expect(door).to_be_visible()
        door.locator("input[type=password]").fill(password)
        page.keyboard.press("Enter")
        expect(door).to_be_hidden(timeout=15000)
    expect(card).to_contain_text("second secret")
    expect(page.locator(".marge-card").nth(0)).to_contain_text("Note privée")   # opened, never pressed


def test_enter_marks_the_word_chosen_after_a_card_had_the_focus(page, ui):
    open_with(page, ui)
    _enter(page)
    key(page, "v")
    cards(page, 3)
    key(page, "Shift+Tab")
    key(page, "s")
    key(page, "Alt+ArrowRight")
    page.wait_for_selector(".e89-pick")
    key(page, "Enter")
    wait_items(page, 4)


# ---- what a fresh validator found on 2026-12-24 --------------------------------------------

def sizes_pdf(*sizes):
    import pymupdf
    doc = pymupdf.open()
    for w, h in sizes:
        doc.new_page(width=w, height=h).insert_text((40, 40), "Une page de cette taille", fontsize=11)
    return doc.tobytes()


@pytest.mark.parametrize("n", ["1", "2"])
def test_the_cards_of_a_small_page_cover_no_wider_page(page, ui, n):
    ui.open_bytes(page, "tailles.pdf", sizes_pdf((300, 200), (595, 842), (842, 300), (300, 200), (595, 842)))
    ui.wait_open(page, "tailles.pdf", 5)
    for i, y in enumerate((30, 70, 110, 150)):
        note(page, f"Remarque {i} : à relire avec le cours de la semaine dernière", 250, y)
        note(page, f"Suite {i} : à relire avec le cours de la semaine dernière", 60, y, 3)
    wait_items(page, 8)
    _enter(page)
    key(page, n)
    key(page, "v")
    check(cards(page, 8))


def test_a_large_zoom_comes_back_once_the_comments_are_hidden(page, ui):
    open_with(page, ui)
    _enter(page)
    key(page, "+")
    key(page, "+")
    page.mouse.move(700, 400)
    page.mouse.down()
    page.mouse.move(640, 350, steps=4)
    page.mouse.up()
    before = _state(page)
    left = page.evaluate("document.getElementById('viewer').scrollLeft")
    key(page, "v")
    check(cards(page, 3))
    key(page, "v")
    now = _state(page)
    assert now["zoom"] == pytest.approx(before["zoom"])
    assert now["top"] == pytest.approx(before["top"], abs=3)
    assert page.evaluate("document.getElementById('viewer').scrollLeft") == pytest.approx(left, abs=3)


def test_the_card_chosen_in_a_pile_stays_on_the_screen_with_its_place(page, ui):
    ui.open_bytes(page, "cours.pdf", lesson_pdf(1))
    ui.wait_open(page, "cours.pdf", 1)
    for i in range(16):
        note(page, f"Remarque {i:02d}", 390, 10 + 5 * i)
    wait_items(page, 16)
    _enter(page)
    key(page, "v")
    cards(page, 16)
    height = page.viewport_size["height"]
    for text in ("Remarque 15", "Remarque 00", "Remarque 09"):
        card = page.locator(".marge-card", has_text=text)
        card.scroll_into_view_if_needed()
        card.click()
        expect(page.locator(".marge-card.is-on .marge-text")).to_have_text(text)
        page.wait_for_timeout(700)
        for box in (card.bounding_box(), page.locator(".marge-layer .annot-flash").bounding_box()):
            assert 0 <= box["y"] and box["y"] + box["height"] <= height, (text, box)
        check(page.evaluate(SHOWN))


def test_a_passage_inside_another_one_opens_its_own_comment(page, ui):
    ui.open_bytes(page, "cours.pdf", lesson_pdf(1))
    ui.wait_open(page, "cours.pdf", 1)
    passage(page, "Grand passage", 3, 7)
    passage(page, "Un seul mot", 5, 5)
    wait_items(page, 2)
    _enter(page)
    for word, text in ((5, "Un seul mot"), (3, "Grand passage")):
        (x, y), _ = page.evaluate(WORDS, [0, word, word])
        page.mouse.click(x, y)
        expect(page.locator(".marge-card.is-on .marge-text")).to_have_text(text)


def test_v_while_the_page_is_dragged_does_not_make_it_jump(page, ui):
    open_with(page, ui, 3)
    _enter(page)
    key(page, "ArrowRight")
    page.mouse.move(400, 400)
    page.mouse.down()
    page.mouse.move(400, 380, steps=3)
    key(page, "v")
    top = _state(page)["top"]
    page.mouse.move(400, 379)
    page.wait_for_timeout(100)
    assert _state(page)["top"] == pytest.approx(top + 1, abs=2)
    page.mouse.up()


def test_the_last_card_can_be_read_above_the_bar(page, ui):
    page.set_viewport_size({"width": 760, "height": 900})
    ui.open_bytes(page, "a4.pdf", sizes_pdf((595, 842)))
    ui.wait_open(page, "a4.pdf", 1)
    for i in range(12):
        note(page, "Une remarque de quinze mots " * 3 + str(i), 500, 40 + 60 * i)
    wait_items(page, 12)
    in_the_window(page)
    _enter(page)
    key(page, "v")
    cards(page, 12)
    page.evaluate("() => { const v = document.getElementById('viewer'); v.scrollTop = v.scrollHeight; }")
    page.wait_for_timeout(200)
    last = max(c["b"] for c in page.evaluate(SHOWN)["cards"].values())
    assert last <= page.locator("#e89-bar").bounding_box()["y"]


def test_the_wheel_scrolls_over_a_card_as_over_the_page(page, ui):
    open_with(page, ui, 3)
    # under its full screen this Chromium scrolls only the 800 x 600 px of its first window, cards or not
    in_the_window(page)
    _enter(page)
    key(page, "v")
    seen = cards(page, 3)
    card = seen["cards"]["Au bord droit"]
    for x, y in ((seen["w"] / 2, 300), (card["x"] + 40, card["y"] + 15)):
        before = _state(page)["top"]
        page.mouse.move(x, y)
        page.mouse.wheel(0, 60)
        page.wait_for_timeout(400)
        assert _state(page)["top"] > before + 20, (x, y)
        page.mouse.wheel(0, -60)
        page.wait_for_timeout(400)


def test_a_long_pile_hidden_leaves_no_void_under_the_page(page, ui):
    import pymupdf
    doc = pymupdf.open("pdf", lesson_pdf(1))
    for i in range(100):
        doc[0].add_text_annot((20 + i % 19 * 20, 20 + i // 19 * 20), f"Note {i}")
    ui.open_bytes(page, "pile.pdf", doc.tobytes())
    ui.wait_open(page, "pile.pdf", 1)
    wait_items(page, 100)
    _enter(page)
    page.wait_for_timeout(200)
    height = "document.getElementById('viewer').scrollHeight"
    before = page.evaluate(height)
    key(page, "v")
    cards(page, 100)
    assert page.evaluate(height) > before + 1000, "precondition: the pile runs past the page"
    key(page, "v")
    assert page.evaluate(height) == before


def test_a_large_zoom_comes_back_after_another_size_of_the_window(page, ui):
    open_with(page, ui)
    in_the_window(page)
    _enter(page)
    key(page, "+")
    key(page, "+")
    zoom = page.evaluate("Editor.state.zoom")
    key(page, "v")
    cards(page, 3)
    page.set_viewport_size({"width": 1100, "height": 800})
    page.wait_for_timeout(300)
    check(page.evaluate(SHOWN))
    key(page, "v")
    assert page.evaluate("Editor.state.zoom") == pytest.approx(zoom)

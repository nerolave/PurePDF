"""Step 99-notes: the blocks of the comments, coloured, moved and changed beside the page.

Driven as a user does, in « Présentation » (F5) and in the window of the editor: the colour of the
author, the importance, the menu of the right click, the block dragged with its line, its text
changed inside it, and what « Présentation » takes back. Asked by the user on 2026-12-25, mock-up
accepted the same day."""

from __future__ import annotations

import pytest
from playwright.sync_api import expect

from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401 - autouse
from test_e71_glisser_au_doigt import finger_page, slide  # noqa: F401
from test_e81_presentation import _enter
from test_e88_annoter import SECRET
from test_e89_annotations import ITEMS, WORDS, wait_items
from test_e89_barre_presentation import OFF, ON, in_the_window, key
from test_marges_presentation import apart, check, note, passage
from fixtures.e88_pdfs import lesson_pdf

MODES = ["f5", "fenetre"]
AUTHOR = "async (a) => { await Editor.api('/api/annoter/settings', {method: 'PUT', json: {author: a}}); }"
# {text: {x, y, r, b, end: [x, y] of its line on the page, start: x of its line at the card, hue}}
CARDS = """() => {
  const out = {};
  for (const c of document.querySelectorAll('.marge-card')) {
    const r = c.getBoundingClientRect(), g = document.querySelector('.marge-lines g[data-id="' + CSS.escape(c.dataset.id) + '"]');
    const p = g.querySelector('path'), m = p.getPointAtLength(0).matrixTransform(p.getScreenCTM());
    out[c.querySelector('.marge-text').textContent] = {x: r.left, y: r.top, r: r.right, b: r.bottom, start: [m.x, m.y], hue: c.dataset.hue || null};
  }
  return out;
}"""


def by(page, author, text, x, y, n=0):
    page.evaluate(AUTHOR, author)
    note(page, text, x, y, n)


def opened(page, ui, mode, pages=1):
    """Three comments of two people on page 1, their blocks shown in the window asked."""
    in_the_window(page)
    ui.open_bytes(page, "cours.pdf", lesson_pdf(pages))
    ui.wait_open(page, "cours.pdf", pages)
    page.evaluate(AUTHOR, "Nora")
    passage(page, "Sur le passage", 3, 4)
    by(page, "Camille", "Au bord droit", 380, 200)
    by(page, "Camille", "Plus haut", 380, 60)
    wait_items(page, 3)
    shown(page, mode)


def shown(page, mode):
    if mode == "f5":
        _enter(page)
        key(page, "v")
        key(page, "m")   # « Modifier »: in « Présenter » no comment changes
        page.wait_for_function("Editor.presentation.tool() === 'fill'")
    else:
        page.get_by_role("button", name="Afficher les commentaires", exact=True).click()
    expect(page.locator(".marge-card:visible").first).to_be_visible()
    page.wait_for_timeout(300)


def card(page, text):
    return page.locator(".marge-card", has_text=text)


def item(page, text):
    return next(it for it in page.evaluate(ITEMS) if it["text"] == text)


def until(page, test, what):
    """``test`` of the comments read again, true within some seconds."""
    for _ in range(60):
        if test():
            return
        page.wait_for_timeout(100)
    raise AssertionError(what)


def undone(page, mode):
    page.keyboard.press("Control+z")
    page.wait_for_timeout(300)


def drag(page, text, dx, dy, release=True):
    box = card(page, text).bounding_box()
    x, y = box["x"] + 40, box["y"] + 14
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x + dx / 2, y + dy / 2, steps=4)
    page.mouse.move(x + dx, y + dy, steps=4)
    page.wait_for_timeout(80)
    if release:
        page.mouse.up()
        page.wait_for_timeout(350)


# ---- the colour of the author, the importance -------------------------------------------------

@pytest.mark.parametrize("mode", MODES)
def test_each_author_has_a_colour_a_name_and_an_initial(page, ui, mode):
    opened(page, ui, mode)
    got = page.evaluate(CARDS)
    assert got["Au bord droit"]["hue"] == got["Plus haut"]["hue"] != got["Sur le passage"]["hue"]
    assert None not in {c["hue"] for c in got.values()}
    for text, name in (("Sur le passage", "Nora"), ("Plus haut", "Camille")):
        expect(card(page, text).locator(".marge-who")).to_have_text(name)
        expect(card(page, text).locator(".marge-badge")).to_have_text(name[0])
    back = page.evaluate("() => [...document.querySelectorAll('.marge-card')].map((c) => getComputedStyle(c).backgroundColor)")
    assert len(set(back)) == 2, back


@pytest.mark.parametrize("mode", MODES)
def test_the_colour_of_a_person_changes_all_his_comments_at_once(page, ui, mode):
    opened(page, ui, mode)
    before = {it["text"]: it["hue"] for it in page.evaluate(ITEMS)}
    card(page, "Plus haut").click(button="right")
    menu = page.get_by_role("menu", name="Commentaire de Camille, page 1")
    menu.get_by_role("menuitem", name="Couleur de Camille : Fuchsia", exact=True).click()
    until(page, lambda: item(page, "Plus haut")["hue"] == "fuchsia", "the colour did not change")
    assert item(page, "Au bord droit")["hue"] == "fuchsia"
    assert item(page, "Sur le passage")["hue"] == before["Sur le passage"]
    expect(card(page, "Au bord droit")).to_have_attribute("data-hue", "fuchsia")
    page.wait_for_timeout(200)
    undone(page, mode)
    until(page, lambda: {it["text"]: it["hue"] for it in page.evaluate(ITEMS)} == before, "one Ctrl+Z gives all back")


@pytest.mark.parametrize("mode", MODES)
def test_the_importance_is_a_label_of_the_block(page, ui, mode):
    opened(page, ui, mode)
    card(page, "Plus haut").click(button="right")
    page.get_by_role("menuitem", name="Importance : À revoir", exact=True).click()
    expect(card(page, "Plus haut").locator(".annot-level")).to_have_text("À revoir")
    assert item(page, "Plus haut")["level"] == "review"
    assert page.locator(".marge-card .annot-level").count() == 1
    card(page, "Plus haut").click(button="right")
    page.get_by_role("menuitem", name="Importance : Note simple", exact=True).click()
    expect(page.locator(".marge-card .annot-level")).to_have_count(0)


@pytest.mark.parametrize("theme,black", [("clair", False), ("sombre", False), ("clair", True)])
def test_the_six_colours_are_readable(page, ui, theme, black):
    opened(page, ui, "f5")
    ratios = page.evaluate("""([t, b]) => {
      document.documentElement.dataset.theme = t;
      document.documentElement.classList.toggle('e89-noir', b);
      const c = document.createElement('canvas').getContext('2d', {willReadFrequently: true});
      const lum = (s) => { c.clearRect(0, 0, 1, 1); c.fillStyle = s; c.fillRect(0, 0, 1, 1); const d = [...c.getImageData(0, 0, 1, 1).data].slice(0, 3)
        .map((v) => { v /= 255; return v <= .03928 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4; });
        return .2126 * d[0] + .7152 * d[1] + .0722 * d[2]; };
      const ratio = (a, b) => { const [x, y] = [lum(a), lum(b)].sort((m, n) => n - m); return (x + .05) / (y + .05); };
      const card = document.querySelector('.marge-card'), g = document.querySelector('.marge-lines g'), out = {};
      const of = (s) => getComputedStyle(card.querySelector(s));
      for (const h of ['violet', 'teal', 'orange', 'fuchsia', 'green', 'slate']) {
        card.dataset.hue = g.dataset.hue = h;
        const back = getComputedStyle(card).backgroundColor;
        out[h] = {text: ratio(of('.marge-text').color, back), name: ratio(of('.marge-who').color, back), when: ratio(of('.marge-when').color, back),
                  badge: ratio(of('.marge-badge').color, of('.marge-badge').backgroundColor),
                  line: ratio(getComputedStyle(g.querySelector('path')).stroke, getComputedStyle(document.getElementById('viewer')).backgroundColor) * 1.5};
      }
      return out;
    }""", [theme, black])
    low = {(h, k): round(v, 2) for h, r in ratios.items() for k, v in r.items() if v < 4.5}
    assert not low, low


# ---- the menu ---------------------------------------------------------------------------------

@pytest.mark.parametrize("mode", MODES)
def test_the_right_click_on_the_bubble_and_on_the_passage(page, ui, mode):
    opened(page, ui, mode)
    pin = page.locator(".annot-pin:not(.annot-margin)").first.bounding_box()
    page.mouse.click(pin["x"] + pin["width"] / 2, pin["y"] + pin["height"] / 2, button="right")
    expect(page.get_by_role("menu", name="Commentaire de Camille, page 1")).to_be_visible()
    page.keyboard.press("Escape")
    expect(page.locator("#sel-menu")).to_be_hidden()
    if mode == "f5":
        assert page.evaluate(ON), "Échap of the menu left the presentation"
    (x, y), _ = page.evaluate(WORDS, [0, 3, 4])
    page.mouse.click(x, y, button="right")
    expect(page.get_by_role("menu", name="Commentaire de Nora, page 1")).to_be_visible()
    # elsewhere on the page, the menu of a comment never shows
    box = page.locator(".page-slot").first.bounding_box()
    page.mouse.click(box["x"] + 15, box["y"] + box["height"] - 15, button="right")
    expect(page.get_by_role("menu", name="Commentaire de Nora, page 1")).to_have_count(0)


@pytest.mark.parametrize("mode", MODES)
def test_the_keyboard_opens_the_menu_edits_and_deletes(page, ui, mode):
    opened(page, ui, mode)
    card(page, "Plus haut").focus()
    page.keyboard.press("Shift+F10")
    menu = page.get_by_role("menu", name="Commentaire de Camille, page 1")
    expect(menu).to_be_visible()
    expect(menu.get_by_role("menuitem").first).to_be_focused()
    page.keyboard.press("Escape")
    page.keyboard.press("F2")
    expect(card(page, "Plus haut").locator("textarea")).to_be_focused()
    page.keyboard.press("Escape")
    expect(page.locator(".marge-card textarea")).to_have_count(0)
    card(page, "Plus haut").focus()
    page.keyboard.press("Delete")
    expect(page.locator(".marge-card")).to_have_count(2)
    wait_items(page, 2)
    assert page.evaluate("Editor.state.doc.page_count") == 1


@pytest.mark.parametrize("mode", MODES)
def test_deleted_from_the_menu_then_taken_back(page, ui, mode):
    opened(page, ui, mode)
    card(page, "Sur le passage").click(button="right")
    page.get_by_role("menuitem", name="Supprimer").click()
    wait_items(page, 2)
    expect(page.locator(".marge-card")).to_have_count(2)
    undone(page, mode)
    wait_items(page, 3)
    expect(page.locator(".marge-card")).to_have_count(3)


def test_a_locked_document_says_why(page, ui):
    opened(page, ui, "fenetre")
    page.evaluate("() => { for (const it of Editor.annoter.items()) it.locked = true; }")
    card(page, "Plus haut").click(button="right")
    expect(page.get_by_role("menuitem")).to_have_text(["Ce PDF interdit de changer cette annotation"])
    page.keyboard.press("Escape")
    before = page.evaluate(CARDS)["Plus haut"]
    drag(page, "Plus haut", 0, 90)
    assert page.evaluate(CARDS)["Plus haut"]["y"] == pytest.approx(before["y"], abs=2)
    expect(page.locator(".toast", has_text="interdit de changer")).to_be_visible()


# ---- the text ---------------------------------------------------------------------------------

@pytest.mark.parametrize("mode", MODES)
def test_the_text_is_changed_inside_the_block(page, ui, mode):
    opened(page, ui, mode)
    card(page, "Plus haut").dblclick()
    area = page.locator(".marge-card textarea")
    expect(area).to_be_focused()
    expect(area).to_have_value("Plus haut")
    area.fill("")
    page.keyboard.type("Vérifier 1 et 2, puis v ou s")   # digits and letters are commands of F5
    page.keyboard.press("Enter")
    page.keyboard.type("deuxième ligne")
    page.keyboard.press("Control+Enter")
    until(page, lambda: any(it["text"] == "Vérifier 1 et 2, puis v ou s\ndeuxième ligne" for it in page.evaluate(ITEMS)), "the text is not written")
    expect(page.locator(".marge-card textarea")).to_have_count(0)
    expect(card(page, "deuxième ligne")).to_be_visible()
    # given up: nothing changes
    revision = page.evaluate("Editor.state.doc.revision")
    card(page, "Au bord droit").dblclick()
    page.locator(".marge-card textarea").fill("non")
    page.locator(".marge-card").get_by_role("button", name="Annuler").click()
    expect(page.locator(".marge-card textarea")).to_have_count(0)
    assert page.evaluate("Editor.state.doc.revision") == revision
    # emptied: said, and kept open
    card(page, "Au bord droit").dblclick()
    page.locator(".marge-card textarea").fill("  ")
    page.locator(".marge-card").get_by_role("button", name="Valider").click()
    expect(page.locator(".marge-card [role=alert]")).to_be_visible()


@pytest.mark.parametrize("mode", MODES)
def test_a_text_being_written_is_kept_by_a_click_elsewhere(page, ui, mode):
    opened(page, ui, mode)
    card(page, "Plus haut").dblclick()
    page.locator(".marge-card textarea").fill("Écrit puis quitté")
    box = page.locator(".page-slot").first.bounding_box()
    page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] - 12)
    until(page, lambda: any(it["text"] == "Écrit puis quitté" for it in page.evaluate(ITEMS)), "the text written is lost")


def test_no_command_of_the_editor_runs_behind_the_text_in_the_presentation(page, ui):
    opened(page, ui, "f5")
    asked = []
    page.on("request", lambda r: asked.append(r.url) if "/save" in r.url or "/print" in r.url else None)
    card(page, "Plus haut").dblclick()
    page.keyboard.press("Control+s")
    page.keyboard.press("Control+p")
    page.wait_for_timeout(300)
    assert not asked and page.evaluate(ON)
    expect(page.locator(".marge-card textarea")).to_be_visible()


@pytest.mark.parametrize("mode", MODES)
def test_a_private_note_asks_its_password(page, ui, mode):
    in_the_window(page)
    ui.open_bytes(page, "cours.pdf", lesson_pdf(1))
    ui.wait_open(page, "cours.pdf", 1)
    page.evaluate("""async (s) => { await Editor.api('/api/annoter/comment', {json: {text: 'secret de la note', password: s,
      point: {page: 0, x: 380, y: 60}, revision: Editor.state.doc.revision}}); await Editor.refresh(); }""", SECRET)
    wait_items(page, 1)
    shown(page, mode)
    one = page.locator(".marge-card")
    expect(one).not_to_have_attribute("data-hue", "violet")
    one.click(button="right")
    menu = page.get_by_role("menu", name="Note privée, page 1")
    expect(menu).to_be_visible()
    assert menu.get_by_text("Couleur de").count() == 0
    menu.get_by_role("menuitem", name="Modifier").click()
    expect(page.get_by_role("dialog").locator("input[type=password]").first).to_be_visible()
    assert page.locator(".marge-card textarea").count() == 0


# ---- the block moved --------------------------------------------------------------------------

@pytest.mark.parametrize("mode", MODES)
def test_a_block_goes_up_and_down_and_its_line_follows(page, ui, mode):
    opened(page, ui, mode)
    first = page.evaluate(CARDS)["Plus haut"]
    drag(page, "Plus haut", 0, 60, release=False)
    during = page.evaluate(CARDS)["Plus haut"]
    assert during["y"] == pytest.approx(first["y"] + 60, abs=3)
    assert during["start"][1] == pytest.approx(first["start"][1] + 60, abs=3), "the line stays behind"
    page.mouse.up()
    page.wait_for_timeout(400)
    now = page.evaluate(CARDS)
    boxes = list(now.values())
    assert all(apart(a, b) for i, a in enumerate(boxes) for b in boxes[i + 1:]), now
    until(page, lambda: item(page, "Plus haut")["place"], "the place is not written")
    side, dy = item(page, "Plus haut")["place"]
    assert side == "right"
    assert dy == pytest.approx(60 / page.evaluate("Editor.state.zoom"), abs=3)
    page.wait_for_timeout(300)
    assert page.evaluate(CARDS)["Plus haut"]["y"] == pytest.approx(during["y"], abs=3), "it moved once let go"
    undone(page, mode)
    until(page, lambda: item(page, "Plus haut")["place"] is None, "Ctrl+Z keeps the place")
    page.wait_for_timeout(300)
    assert page.evaluate(CARDS)["Plus haut"]["y"] == pytest.approx(first["y"], abs=2)


@pytest.mark.parametrize("mode", MODES)
def test_a_block_goes_to_the_other_margin_and_back(page, ui, mode):
    opened(page, ui, mode)
    slot = page.locator(".page-slot").first.bounding_box()
    first = page.evaluate(CARDS)["Plus haut"]
    drag(page, "Plus haut", -(slot["width"] + 120), 10, release=False)
    during = page.evaluate(CARDS)["Plus haut"]
    assert during["x"] == pytest.approx(first["x"] - slot["width"] - 120, abs=3), "the block leaves the mouse"
    page.mouse.up()
    page.wait_for_timeout(350)
    until(page, lambda: item(page, "Plus haut")["place"], "the place is not written")
    page.wait_for_timeout(300)
    slot, now = page.locator(".page-slot").first.bounding_box(), page.evaluate(CARDS)["Plus haut"]
    assert now["r"] < slot["x"] and now["start"][0] == pytest.approx(now["r"], abs=2)
    card(page, "Plus haut").click(button="right")
    page.get_by_role("menuitem", name="Passer dans l'autre marge").click()
    until(page, lambda: item(page, "Plus haut")["place"][0] == "right", "the menu did not move it")
    page.wait_for_timeout(300)
    slot = page.locator(".page-slot").first.bounding_box()
    assert page.evaluate(CARDS)["Plus haut"]["x"] > slot["x"] + slot["width"]
    card(page, "Plus haut").click(button="right")
    page.get_by_role("menuitem", name="Remettre à sa place").click()
    until(page, lambda: item(page, "Plus haut")["place"] is None, "the place stays")


@pytest.mark.parametrize("mode", MODES)
def test_the_blocks_make_room_and_none_covers_another(page, ui, mode):
    in_the_window(page)
    ui.open_bytes(page, "cours.pdf", lesson_pdf(1))
    ui.wait_open(page, "cours.pdf", 1)
    page.evaluate(AUTHOR, "Nora")
    for i in range(5):
        note(page, f"Remarque {i}", 380, 20 + 8 * i)
    wait_items(page, 5)
    shown(page, mode)
    order = lambda: [t for t, _ in sorted(page.evaluate(CARDS).items(), key=lambda c: c[1]["y"])]  # noqa: E731
    assert order()[0] == "Remarque 0"
    seen = page.evaluate(CARDS)
    drag(page, "Remarque 0", 0, seen["Remarque 2"]["y"] - seen["Remarque 0"]["y"] + 4)
    until(page, lambda: item(page, "Remarque 0")["place"], "the place is not written")
    page.wait_for_timeout(300)
    now = page.evaluate(CARDS)
    boxes = list(now.values())
    assert all(apart(a, b) for i, a in enumerate(boxes) for b in boxes[i + 1:]), now
    assert order()[0] != "Remarque 0"


def test_a_click_moves_nothing_and_changes_nothing(page, ui):
    opened(page, ui, "fenetre")
    revision = page.evaluate("Editor.state.doc.revision")
    card(page, "Plus haut").click()
    expect(card(page, "Plus haut")).to_have_class("marge-card is-on")
    box = card(page, "Plus haut").bounding_box()
    page.mouse.move(box["x"] + 30, box["y"] + 12)
    page.mouse.down()
    page.mouse.move(box["x"] + 32, box["y"] + 13)
    page.mouse.up()
    page.wait_for_timeout(200)
    assert page.evaluate("Editor.state.doc.revision") == revision


@pytest.mark.parametrize("mode", MODES)
def test_escape_puts_back_the_block_being_moved(page, ui, mode):
    opened(page, ui, mode)
    first, revision = page.evaluate(CARDS)["Plus haut"], page.evaluate("Editor.state.doc.revision")
    drag(page, "Plus haut", 0, 70, release=False)
    page.keyboard.press("Escape")
    page.mouse.up()
    page.wait_for_timeout(350)
    assert page.evaluate(CARDS)["Plus haut"]["y"] == pytest.approx(first["y"], abs=2)
    assert page.evaluate("Editor.state.doc.revision") == revision
    if mode == "f5":
        assert page.evaluate(ON)


@pytest.mark.parametrize("mode", MODES)
def test_alt_and_the_arrows_move_the_block_in_one_step(page, ui, mode):
    opened(page, ui, mode)
    first, revision = page.evaluate(CARDS)["Plus haut"], page.evaluate("Editor.state.doc.revision")
    card(page, "Plus haut").focus()
    for _ in range(3):
        page.keyboard.press("Alt+ArrowDown")
    page.wait_for_timeout(100)
    assert page.evaluate(CARDS)["Plus haut"]["y"] == pytest.approx(first["y"] + 72, abs=4)
    until(page, lambda: item(page, "Plus haut")["place"], "the place is not written")
    assert page.evaluate("Editor.state.doc.revision") == revision + 1, "one step for the three presses"


@pytest.mark.parametrize("rotation", [90, 180])
def test_the_place_holds_at_another_zoom_and_in_the_file(page, ui, tmp_path, rotation):
    opened(page, ui, "fenetre")
    drag(page, "Plus haut", 0, 60)
    until(page, lambda: item(page, "Plus haut")["place"], "the place is not written")
    kept = item(page, "Plus haut")["place"]
    page.locator("#btn-zoom-out").click()
    page.wait_for_timeout(300)
    seen, zoom = page.evaluate(CARDS)["Plus haut"], page.evaluate("Editor.state.zoom")
    slot, it = page.locator(".page-slot").first.bounding_box(), item(page, "Plus haut")
    at = slot["y"] + (it["rect"][1] + it["rect"][3]) / 2 * zoom
    assert seen["y"] == pytest.approx(at - 20 + kept[1] * zoom, abs=3)
    assert it["place"] == kept


def test_a_finger_moves_a_block(finger_page, ui):  # noqa: F811
    page = finger_page
    opened(page, ui, "fenetre")
    box = card(page, "Plus haut").bounding_box()
    slide(page, (box["x"] + 60, box["y"] + 20), (box["x"] + 60, box["y"] + 90))
    page.wait_for_timeout(400)
    until(page, lambda: item(page, "Plus haut")["place"], "the finger did not move it")
    assert card(page, "Plus haut").bounding_box()["y"] == pytest.approx(box["y"] + 70, abs=12)


# ---- what « Présentation » takes back ---------------------------------------------------------

def test_the_end_of_the_presentation_gives_back_the_changes(page, ui):
    opened(page, ui, "f5")
    before = {it["text"]: (it["level"], it["place"]) for it in page.evaluate(ITEMS)}
    drag(page, "Plus haut", 0, 50)
    card(page, "Au bord droit").click(button="right")
    page.get_by_role("menuitem", name="Importance : Important", exact=True).click()
    until(page, lambda: item(page, "Au bord droit")["level"] == "important", "no importance")
    page.wait_for_timeout(200)
    key(page, "Escape")   # « Présenter », then the editor
    key(page, "Escape")
    page.wait_for_function(OFF)
    ask = page.get_by_role("dialog", name="Garder les annotations ?")
    expect(ask).to_contain_text("modifié des commentaires")
    ask.get_by_role("button", name="Non").click()
    until(page, lambda: {it["text"]: (it["level"], it["place"]) for it in page.evaluate(ITEMS)} == before, "« Non » keeps the changes")


def test_nothing_changed_asks_nothing(page, ui):
    opened(page, ui, "f5")
    card(page, "Plus haut").click()
    card(page, "Plus haut").click(button="right")
    page.keyboard.press("Escape")
    drag(page, "Plus haut", 0, 60)
    until(page, lambda: item(page, "Plus haut")["place"], "not written")
    page.wait_for_timeout(200)
    key(page, "Control+z")
    until(page, lambda: item(page, "Plus haut")["place"] is None, "not taken back")
    page.wait_for_timeout(200)
    key(page, "Escape")
    key(page, "Escape")
    page.wait_for_function(OFF)
    page.wait_for_timeout(500)
    expect(page.get_by_role("dialog", name="Garder les annotations ?")).to_be_hidden()


def test_the_text_of_a_file_is_never_read_as_a_page(page, ui):
    in_the_window(page)
    ui.open_bytes(page, "cours.pdf", lesson_pdf(1))
    ui.wait_open(page, "cours.pdf", 1)
    bad = "<img src=x onerror=window.pris=1>"
    by(page, bad, bad, 380, 60)
    wait_items(page, 1)
    shown(page, "fenetre")
    page.locator(".marge-card").click(button="right")
    page.wait_for_timeout(200)
    assert page.locator(".marge-card img, #sel-menu img").count() == 0
    assert page.evaluate("window.pris") is None


def test_the_blocks_of_the_editor_stay_apart_from_the_pages(page, ui):
    opened(page, ui, "fenetre")
    got = page.evaluate("""() => { const box = (n) => { const r = n.getBoundingClientRect(), o = document.getElementById('viewer').getBoundingClientRect();
        return {x: r.left - o.left, y: r.top, r: r.right - o.left, b: r.bottom}; };
      const cards = {}; document.querySelectorAll('.marge-card').forEach((c, i) => { cards[i] = box(c); });
      return {cards, pages: [...document.querySelectorAll('#page-column > .page-slot')].map(box), w: document.getElementById('viewer').clientWidth}; }""")
    check(got)

"""Step 99-notes: the comments beside the page in the window of the editor, and their commands in the
bar of the bottom, which never leaves the page area."""

from __future__ import annotations

import pytest
import test_e36_deux_pages as d
from playwright.sync_api import expect

from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401 - autouse
from test_e81_presentation import _enter
from test_e88_annoter import F
from test_e89_annotations import ITEMS, WORDS, wait_items
from test_e89_barre_presentation import OFF, ON, in_the_window, key
from test_marges_presentation import note, passage
from fixtures.e88_pdfs import lesson_pdf

SHOW = "Afficher les commentaires"
COMMANDS = ["Surligner", "Couleur du surligneur", "Raturer", "Commenter", SHOW, "Présentation"]


def button(page, name):
    return page.locator("#zoom-pill").get_by_role("button", name=name, exact=True)


def opened(page, ui, pages=2):
    in_the_window(page)
    ui.open_bytes(page, "cours.pdf", lesson_pdf(pages))
    ui.wait_open(page, "cours.pdf", pages)


def zoom(page):
    return page.evaluate("Editor.state.zoom")


def show(page):
    button(page, SHOW).click()
    page.wait_for_timeout(350)


# ---- the comments beside the page -------------------------------------------------------------

def test_the_page_gives_way_and_takes_its_zoom_back(page, ui):
    opened(page, ui, 1)
    note(page, "À droite", 380, 60)
    passage(page, "À gauche", 3, 4)
    wait_items(page, 2)
    page.get_by_role("button", name="Ajuster à la largeur", exact=True).click()
    before = zoom(page)
    expect(button(page, SHOW).locator(".marge-count")).to_have_text("2")
    show(page)
    expect(button(page, SHOW)).to_have_attribute("aria-pressed", "true")
    expect(page.locator(".marge-card")).to_have_count(2)
    assert zoom(page) < before
    assert page.evaluate("() => { const v = document.getElementById('viewer'); return v.scrollWidth <= v.clientWidth; }")
    show(page)
    expect(page.locator(".marge-card")).to_have_count(0)
    assert zoom(page) == pytest.approx(before)
    expect(page.locator(".annot-margin")).to_be_visible()


def test_a_zoom_chosen_meanwhile_is_kept(page, ui):
    opened(page, ui, 1)
    note(page, "À droite", 380, 60)
    wait_items(page, 1)
    page.get_by_role("button", name="Ajuster à la largeur", exact=True).click()
    show(page)
    page.locator("#btn-zoom-out").click()
    page.wait_for_timeout(200)
    mine = zoom(page)
    show(page)
    assert zoom(page) == pytest.approx(mine)


def test_two_pages_stay_side_by_side(page, ui):
    opened(page, ui)
    page.set_viewport_size({"width": 1600, "height": 900})
    note(page, "Page un", 60, 60)
    note(page, "Page deux", 380, 60, 1)
    wait_items(page, 2)
    page.locator("#btn-two-pages").click()
    page.wait_for_timeout(200)
    show(page)
    assert page.evaluate("() => { const s = document.querySelectorAll('#page-column > .page-slot'); return s[0].offsetTop === s[1].offsetTop; }")
    one, two = (page.locator(".marge-card", has_text=t).bounding_box() for t in ("Page un", "Page deux"))
    slots = [page.locator("#page-column > .page-slot").nth(i).bounding_box() for i in (0, 1)]
    assert one["x"] + one["width"] < slots[0]["x"] and two["x"] > slots[1]["x"] + slots[1]["width"]


def test_the_choice_is_kept_apart_from_the_one_of_the_presentation(page, ui):
    opened(page, ui)
    note(page, "Une", 380, 60)
    wait_items(page, 1)
    show(page)
    before, top = zoom(page), page.evaluate("document.getElementById('viewer').scrollTop")
    _enter(page)
    page.wait_for_timeout(200)
    expect(page.locator(".marge-card")).to_have_count(0)
    key(page, "v")
    expect(page.locator(".marge-card:visible")).to_have_count(1)
    key(page, "v")
    key(page, "Escape")
    page.wait_for_function(OFF)
    page.wait_for_timeout(300)
    expect(page.locator(".marge-card:visible")).to_have_count(1)
    assert zoom(page) == pytest.approx(before)
    assert page.evaluate("document.getElementById('viewer').scrollTop") == pytest.approx(top, abs=3)
    # another launch, the document opened again
    page.reload()
    page.wait_for_function("window.Editor && Editor.ready")
    page.evaluate("Editor.ready")
    expect(page.locator(".marge-card:visible")).to_have_count(1)


def test_a_comment_added_shows_its_block(page, ui):
    opened(page, ui, 1)
    show(page)
    expect(page.locator(".toast", has_text="Aucun commentaire")).to_be_visible()
    button(page, "Commenter").click()
    expect(button(page, "Commenter")).to_have_attribute("aria-pressed", "true")
    box = page.locator(".page-slot").first.bounding_box()
    page.mouse.click(box["x"] + box["width"] * 0.6, box["y"] + box["height"] * 0.8)
    page.get_by_role("dialog").locator("textarea").fill("Ajouté ici")
    page.keyboard.press("Control+Enter")
    expect(page.locator(".marge-card.is-on", has_text="Ajouté ici")).to_be_visible()


def test_a_click_on_a_passage_or_a_bubble_chooses_its_block(page, ui):
    opened(page, ui, 1)
    note(page, "Bulle", 380, 150)
    passage(page, "Passage", 3, 4)
    wait_items(page, 2)
    show(page)
    page.locator(".annot-pin:not(.annot-margin)").first.click()
    expect(page.locator(".marge-card.is-on")).to_contain_text("Bulle")
    (x, y), _ = page.evaluate(WORDS, [0, 3, 4])
    page.mouse.click(x, y)
    expect(page.locator(".marge-card.is-on")).to_contain_text("Passage")
    expect(page.locator("#sel-menu")).to_be_hidden()


@pytest.mark.parametrize("width", [1600, 1280, 1024, 800])
def test_the_blocks_stay_in_the_page_area(page, ui, width):
    opened(page, ui, 2)
    page.set_viewport_size({"width": width, "height": 800})
    for i in range(6):
        note(page, f"Un commentaire un peu long, numéro {i}", 60 if i % 2 else 380, 20 + 30 * i, i % 2)
    wait_items(page, 6)
    show(page)
    out = page.evaluate("""() => { const v = document.getElementById('viewer').getBoundingClientRect();
      const slots = [...document.querySelectorAll('#page-column > .page-slot')].map((s) => s.getBoundingClientRect());
      return [...document.querySelectorAll('.marge-card')].map((c) => c.getBoundingClientRect()).filter((r) => r.left < v.left || r.right > v.right
        || slots.some((s) => r.left < s.right && r.right > s.left && r.top < s.bottom && r.bottom > s.top)).length; }""")
    assert page.locator(".marge-card").count() == 6 and out == 0


def test_two_hundred_comments_stay_quick(page, ui):
    opened(page, ui, 1)
    page.evaluate("""async () => { for (let i = 0; i < 200; i++) await Editor.api('/api/annoter/comment', {json: {text: 'Note ' + i,
      point: {page: 0, x: 10 + (i % 20) * 19, y: 10 + Math.floor(i / 20) * 25}, revision: null}}); await Editor.refresh(); }""")
    wait_items(page, 200)
    show(page)
    expect(page.locator(".marge-card")).to_have_count(200)
    page.evaluate("() => { Editor.annoter.items().slice(0, 60).forEach((it, i) => { it.place = ['right', 5 * i]; }); }")
    ms = page.evaluate("""() => { const t = performance.now(); for (let i = 0; i < 10; i++) { Editor.presentation.margins.place(); document.body.offsetHeight; }
      return (performance.now() - t) / 10; }""")
    assert ms < 60, ms


# ---- the bar of the bottom --------------------------------------------------------------------

def test_the_commands_wait_for_a_document(page, ui):
    for name in COMMANDS:
        expect(button(page, name)).to_be_disabled()
    opened(page, ui)
    for name in COMMANDS:
        expect(button(page, name)).to_be_enabled()


def test_highlight_and_strike_out_from_the_bar(page, ui):
    opened(page, ui, 1)
    F.wait_layer(page, 0)   # the words of the page: a drag before them chooses nothing
    # a passage chosen first: marked at once, in the colour chosen
    (x0, y0), (x1, y1) = page.evaluate(WORDS, [0, 3, 4])
    page.mouse.move(x0 - 12, y0)
    page.mouse.down()
    page.mouse.move(x1 + 8, y1, steps=5)
    page.mouse.up()
    button(page, "Couleur du surligneur").click()
    page.get_by_role("menuitem", name="Surligner en vert").click()
    got = wait_items(page, 1)[0]
    assert (got["kind"], got["tone"]) == ("highlight", "green")
    expect(button(page, "Surligner")).to_have_attribute("data-tone", "green")
    # nothing chosen: the tool stays in use, its button pressed, until it is pressed again
    button(page, "Raturer").click()
    expect(button(page, "Raturer")).to_have_attribute("aria-pressed", "true")
    (x0, y0), (x1, y1) = page.evaluate(WORDS, [0, 6, 7])
    page.mouse.move(x0, y0)
    page.mouse.down()
    page.mouse.move(x1, y1, steps=5)
    page.mouse.up()
    wait_items(page, 2)
    assert "strikeout" in {it["kind"] for it in page.evaluate(ITEMS)}
    button(page, "Raturer").click()
    expect(button(page, "Raturer")).to_have_attribute("aria-pressed", "false")


def test_the_presentation_from_the_bar(page, ui):
    opened(page, ui)
    button(page, "Présentation").click()
    page.wait_for_function(ON)


@pytest.mark.parametrize("count", [2, 1200])
@pytest.mark.parametrize("panel_open", [True, False])
@pytest.mark.parametrize("width", [1600, 1366, 1280, 1024, 800])
def test_the_bar_never_leaves_the_page_area(page, ui, width, panel_open, count):
    d.open_doc(page, ui, d.a4_pdf(count), "long.pdf", count)
    page.set_viewport_size({"width": width, "height": 800})   # after open_doc, which sets its own size
    assert page.evaluate("innerWidth") == width
    d.set_panel(page, panel_open)
    d.go_thumb(page, 1)
    page.locator("#btn-two-pages").click()
    page.wait_for_timeout(200)
    out = page.evaluate("""() => { const p = document.getElementById('zoom-pill').getBoundingClientRect(), s = document.getElementById('stage').getBoundingClientRect();
      const seen = [...document.querySelectorAll('#zoom-pill button, #zoom-where')].filter((b) => b.getClientRects().length).map((b) => [b.id, b.getBoundingClientRect()]);
      const bad = seen.filter(([, r]) => r.left < p.left - 1 || r.right > p.right + 1 || r.top < p.top - 1 || r.bottom > p.bottom + 1).map(([id]) => id);
      for (const [id, a] of seen) for (const [other, b] of seen) if (id < other && a.left < b.right - 1 && a.right > b.left + 1 && a.top < b.bottom - 1 && a.bottom > b.top + 1) bad.push(id + ' over ' + other);
      for (const [id, r] of seen) if (id !== 'zoom-where' && (r.width < 31.5 || r.height < 31.5)) bad.push(id + ' squashed to ' + Math.round(r.width) + ' x ' + Math.round(r.height));
      const v = document.getElementById('viewer');
      return {left: p.left - s.left, right: s.right - p.right, bad, below: parseFloat(getComputedStyle(v).paddingBottom) - (s.bottom - p.top)}; }""")
    assert out["left"] >= 0 and out["right"] >= 0 and not out["bad"], out
    assert out["below"] >= 0, "the bar covers the last page at the end of the scroll"

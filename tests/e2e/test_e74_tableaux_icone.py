"""Step 74, recette 74 points 1 to 6 and 8 in the page: the icon of each table, its colours, its
menu, the whole table in the clipboard and in a file."""

from __future__ import annotations

import io
import re
import zipfile

import pytest
from lxml import etree
from playwright.sync_api import expect

from app.engine import ocr
from fixtures import e05_pdfs
from fixtures import e33_pdfs as F33
from fixtures import e74_pdfs as F

ENTRIES = ["Copier le tableau entier", "Copier le tableau de cette page", "Copier le tableau en entier en texte",
           "Enregistrer pour Excel…", "Enregistrer en CSV…", "Relire le tableau…"]   # the last one by step 99
ACCENTS = ["bleu-electrique", "cobalt", "glacier", "indigo", "rose", "orange", "framboise", "ambre"]


def text_of(rows: list) -> str:
    return "\n".join("\t".join(row) for row in rows)


def tags(page, n: int = 0):
    return page.locator(f'.page-slot[data-page="{n}"] > .tab-layer .tab-tag')


def open_long(page, server, pages: int = 3, **options):
    """A table over several pages, its icon once the pages are joined."""
    F33.open_pdf(page, server, F.long_table(pages, **options), "stock.pdf", pages)
    expect(tags(page)).to_have_text(f"Tableau, {pages} pages", timeout=20000)
    return tags(page)


def open_menu(page, tag):
    tag.click()
    menu = page.locator("#sel-menu")
    expect(menu).to_be_visible()
    return menu


def colour(locator) -> tuple[int, ...]:
    """The colour of a text as the screen shows it, whatever the way it is written."""
    return tuple(locator.evaluate("""(el) => {
      const c = document.createElement('canvas').getContext('2d');
      c.fillStyle = getComputedStyle(el).color; c.fillRect(0, 0, 1, 1);
      return [...c.getImageData(0, 0, 1, 1).data].slice(0, 3); }"""))


def contrast_on_white(rgb) -> float:
    def part(v):
        v /= 255
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4

    return 1.05 / (0.2126 * part(rgb[0]) + 0.7152 * part(rgb[1]) + 0.0722 * part(rgb[2]) + 0.05)


# ---- point 1 ---------------------------------------------------------------------------------

def test_the_icon_is_over_the_corner_of_the_table(page, server):
    F33.open_pdf(page, server, F.long_table(1), "stock.pdf", 1)
    tag = tags(page)
    expect(tag).to_have_text("Tableau")
    expect(tag.locator("svg")).to_be_visible()
    place = page.evaluate("""() => {
      const s = document.querySelector('.page-slot').getBoundingClientRect();
      const t = document.querySelector('.tab-tag').getBoundingClientRect();
      const z = Editor.state.zoom;
      return { left: (t.left - s.left) / z, bottom: (t.bottom - s.top) / z, top: (t.top - s.top) / z }; }""")
    assert abs(place["left"] - 72) < 3       # the left edge of the table
    assert 120 < place["bottom"] <= 130      # just over its top edge (130)
    assert place["top"] >= 84                # under the sentence before it, never on it


def test_the_tile_is_alone_without_room(page, server):
    """A text stands close over the table, at the right of its corner: the tile fits, not its text."""
    import pymupdf

    doc = pymupdf.open()
    one = F.new_page(doc)
    F.write(one, 150, 96, "Un titre posé juste au-dessus du tableau", 12)
    F.draw(one, [F.HEAD] + F.goods(0, 4), 100)
    two = F.new_page(doc)
    F.write(two, 72, 97, "Un titre qui touche le tableau", 12)
    F.draw(two, [F.HEAD] + F.goods(0, 4), 100)
    F33.open_pdf(page, server, F.done(doc), "serre.pdf", 2)
    tag = tags(page)
    expect(tag).to_have_attribute("aria-label", "Tableau")
    expect(tag.locator("span")).to_be_hidden()
    page.locator('.page-slot[data-page="1"]').scroll_into_view_if_needed()
    tag = tags(page, 1)
    expect(tag.locator("span")).to_be_hidden()
    # nothing over it: the tile is in the margin, never on a word
    for n in (0, 1):
        expect(tags(page, n)).to_be_visible()  # a tile not drawn yet passes to_be_hidden above
        assert page.evaluate("""(n) => {
          const slot = document.querySelector('.page-slot[data-page="' + n + '"]');
          const t = slot.querySelector('.tab-tag').getBoundingClientRect();
          return [...slot.querySelectorAll('.sel-w')].filter((w) => { const b = w.getBoundingClientRect();
            return b.left < t.right - 1 && b.right > t.left + 1 && b.top < t.bottom - 2 && b.bottom > t.top + 2; })
            .map((w) => w.textContent); }""", n) == []


def test_the_icon_belongs_to_the_tool_select_alone(page, server, ui):
    F33.open_pdf(page, server, F.long_table(1), "stock.pdf", 1)
    expect(tags(page)).to_be_visible()
    ui.click_command(page, "Texte")
    expect(page.locator("#btn-select")).to_have_attribute("aria-pressed", "false")
    expect(tags(page)).to_be_hidden()
    page.locator("#btn-select").click()
    expect(tags(page)).to_be_visible()
    page.emulate_media(media="print")
    expect(tags(page)).to_be_hidden()


def test_the_pages_after_the_first_say_the_rest_of_the_table(page, server):
    open_long(page, server)
    for n in (1, 2):
        page.locator(f'.page-slot[data-page="{n}"]').scroll_into_view_if_needed()
        expect(tags(page, n)).to_have_attribute("aria-label", "Suite du tableau")


# ---- point 2 ---------------------------------------------------------------------------------

@pytest.mark.parametrize("theme", ["clair", "sombre"])
def test_the_colours_at_rest_and_at_the_hover(page, server, theme):
    """Pastel at rest, then the full colour, readable on the page, for the eight accents."""
    F33.open_pdf(page, server, F.long_table(1), "stock.pdf", 1)
    tag = tags(page)
    expect(tag).to_be_visible()
    seen = set()
    for accent in ACCENTS:
        page.evaluate("""([theme, accent]) => { const d = document.documentElement.dataset;
          d.theme = theme; if (accent === 'bleu-electrique') delete d.accent; else d.accent = accent; }""", [theme, accent])
        page.mouse.move(2, 2)
        expect(page.locator(".tab-hl")).to_have_count(0)
        rest = colour(tag)
        tag.hover()
        expect(page.locator(".tab-hl")).to_have_count(1)
        full = colour(tag)
        assert contrast_on_white(full) >= 4.5, (accent, full)
        assert contrast_on_white(rest) < contrast_on_white(full) - 1, (accent, rest, full)
        seen.add(full)
    assert len(seen) == len(ACCENTS)


def test_the_hover_colours_the_table_on_all_its_pages_while_the_menu_is_open(page, server):
    tag = open_long(page, server)
    page.evaluate("() => { document.querySelector('#viewer').dataset.seen = '1'; }")
    tag.hover()
    expect(page.locator('.page-slot[data-page="0"] .tab-hl')).to_have_count(1)
    open_menu(page, tag)
    page.mouse.move(2, 2)
    expect(page.locator('.page-slot[data-page="0"] .tab-hl')).to_have_count(1)
    rendered = page.evaluate("() => [...document.querySelectorAll('.page-slot > .tab-layer')].length")
    assert rendered >= 2  # the next page is drawn too
    expect(page.locator(".tab-hl")).to_have_count(rendered)
    page.keyboard.press("Escape")
    expect(page.locator("#sel-menu")).to_be_hidden()


def test_the_colour_leaves_with_the_mouse(page, server):
    F33.open_pdf(page, server, F.long_table(1), "stock.pdf", 1)
    tags(page).hover()
    expect(page.locator(".tab-hl")).to_have_count(1)
    page.mouse.move(2, 2)
    expect(page.locator(".tab-hl")).to_have_count(0)
    # a menu opened then closed by a click elsewhere leaves nothing coloured
    open_menu(page, tags(page))
    page.mouse.click(5, 300)
    expect(page.locator("#sel-menu")).to_be_hidden()
    page.mouse.move(2, 2)
    expect(page.locator(".tab-hl")).to_have_count(0)


# ---- point 3 ---------------------------------------------------------------------------------

def test_the_menu_of_a_table_of_several_pages(page, server):
    menu = open_menu(page, open_long(page, server))
    assert menu.get_by_role("menuitem").all_inner_texts() == ENTRIES


def test_the_menu_by_the_keyboard_for_a_table_of_one_page(page, server):
    F33.open_pdf(page, server, F.long_table(1), "stock.pdf", 1)
    tag = tags(page)
    expect(tag).to_be_visible()
    for _ in range(60):   # by the key itself: the focus of a script does not colour
        if tag.evaluate("(el) => el === document.activeElement"):
            break
        page.keyboard.press("Tab")
    expect(page.locator(".tab-hl")).to_have_count(1)
    page.keyboard.press("Enter")
    menu = page.locator("#sel-menu")
    expect(menu).to_be_visible()
    assert menu.get_by_role("menuitem").all_inner_texts() == [e for e in ENTRIES if "cette page" not in e]
    expect(menu.get_by_role("menuitem").first).to_be_focused()
    page.keyboard.press("Escape")
    expect(menu).to_be_hidden()
    expect(tag).to_be_focused()


def test_the_right_click_follows_the_same_rules(page, server):
    open_long(page, server)
    F33.clear_clipboard(page)
    F33.right_click(page, 0, 120, 145)
    menu = page.locator("#sel-menu")
    expect(menu).to_be_visible()
    assert menu.get_by_role("menuitem").all_inner_texts() == [
        "Copier le tableau", "Copier le tableau de cette page", "Enregistrer le tableau en CSV…",
        "Relire le tableau…", "Copier tout le texte du document"]
    menu.get_by_role("menuitem", name="Copier le tableau", exact=True).click()
    got = F33.read_clipboard(page, "text/plain")
    assert got["text/plain"] == text_of(F.long_rows(3))


# ---- points 4 and 5 --------------------------------------------------------------------------

def test_copy_the_whole_table_then_the_page_alone(page, server):
    tag = open_long(page, server, 4)
    F33.clear_clipboard(page)
    open_menu(page, tag).get_by_role("menuitem", name=ENTRIES[0]).click()
    got = F33.read_clipboard(page, "text/plain")
    assert got["text/plain"] == text_of(F.long_rows(4))
    assert got["text/html"].count("<tr>") == 25 and got["text/html"].count("Référence") == 1
    expect(page.get_by_text("Tableau copié, 4 pages.").first).to_be_visible()
    F33.clear_clipboard(page)
    open_menu(page, tag).get_by_role("menuitem", name=ENTRIES[1]).click()
    assert F33.read_clipboard(page, "text/plain")["text/plain"] == text_of([F.HEAD] + F.goods(0, 6))


def test_copy_the_whole_table_as_text(page, server):
    tag = open_long(page, server)
    F33.clear_clipboard(page)
    open_menu(page, tag).get_by_role("menuitem", name=ENTRIES[2]).click()
    got = F33.read_clipboard(page, "text/plain")
    assert got["text/plain"] == text_of(F.long_rows(3))
    assert not got.get("text/html")


@pytest.mark.parametrize("entry, name", [(ENTRIES[3], "stock_page1_tableau1.xlsx"), (ENTRIES[4], "stock_page1_tableau1.csv")])
def test_save_the_whole_table(page, server, entry, name):
    tag = open_long(page, server)
    menu = open_menu(page, tag)
    with page.expect_download() as download:
        menu.get_by_role("menuitem", name=entry).click()
    assert download.value.suggested_filename == name
    data = open(download.value.path(), "rb").read()
    if name.endswith(".csv"):
        assert data.decode("utf-8-sig") == "".join(";".join(r) + "\r\n" for r in F.long_rows(3))
        return
    with zipfile.ZipFile(io.BytesIO(data)) as pack:
        sheet = etree.fromstring(pack.read("xl/worksheets/sheet1.xml"))
    assert len(sheet.findall(".//{*}row")) == 19


def test_a_failure_of_the_whole_reading_is_said(page, server):
    tag = open_long(page, server)
    page.route(re.compile(r"/api/tableaux/whole/"), lambda route: route.fulfill(
        status=503, content_type="application/json", body='{"error": "tables_failed", "detail": ""}'))
    open_menu(page, tag).get_by_role("menuitem", name=ENTRIES[0]).click()
    expect(page.get_by_text("Le tableau n'a pas pu être lu en entier").first).to_be_visible()


# ---- points 6 and 8 --------------------------------------------------------------------------

def test_the_picture_of_a_table_gets_its_icon(page, server, monkeypatch):
    folder = e05_pdfs.tessdata_dir()
    if folder is None:
        pytest.skip("no tessdata folder with fra and eng above tests/")
    monkeypatch.setenv(ocr.ENV, str(folder))
    F33.open_pdf(page, server, F.picture_in_text(), "releve.pdf", 1)
    expect(tags(page)).to_have_attribute("aria-label", "Tableau", timeout=30000)
    F33.clear_clipboard(page)
    open_menu(page, tags(page)).get_by_role("menuitem", name=ENTRIES[0]).click()
    assert F33.read_clipboard(page, "text/plain")["text/plain"] == text_of([F.HEAD] + F.goods(0, 8))


def test_prose_in_two_columns_has_no_icon(page, server):
    F33.open_pdf(page, server, F.prose(), "lettre.pdf", 1)
    page.wait_for_function("() => Editor.selection.tables.has(0)")
    page.wait_for_timeout(500)
    expect(page.locator(".tab-tag")).to_have_count(0)

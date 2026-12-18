"""Step 38, the navigation pane « Pages » | « Signets »: points 6, 6 bis and 7 of the recipe, and the
bookmarks of the human's PDF.

The pane is the column of the thumbnails, its tabs in its header; each bookmark is clicked by its
title, as a user does. The opening of an address goes through app.engine.liens._open_external,
replaced by a record (declared substitution, recipe point 9).
"""

from __future__ import annotations

import re
from pathlib import Path

import pymupdf
import pytest
from playwright.sync_api import expect

from app.engine import liens
from fixtures import e38_pdfs

SAMPLES = Path(__file__).resolve().parents[2]
SAMPLES = next((p / "echantillons" / "liens" for p in [SAMPLES, *SAMPLES.parents]
                if (p / "echantillons" / "liens").is_dir()), SAMPLES / "echantillons" / "liens")

VIEW = """() => {
  const v = document.getElementById('viewer'), s = getComputedStyle(v), i = Editor.state.page;
  const slot = v.querySelector('.page-slot[data-page="' + i + '"]'), z = Editor.state.zoom;
  return { page: i, zoom: z, y: (v.scrollTop + parseFloat(s.paddingTop) - slot.offsetTop) / z,
           bottom: v.scrollTop + v.clientHeight >= v.scrollHeight - 1,
           availW: v.clientWidth - parseFloat(s.paddingLeft) - parseFloat(s.paddingRight) - 2 };
}"""


@pytest.fixture
def opened(monkeypatch):
    calls = []
    monkeypatch.setattr(liens, "_open_external", calls.append)
    return calls


def open_corpus(page, ui, folder: Path) -> None:
    path = e38_pdfs.liens_pdf(folder)
    page.evaluate("p => Editor._openPath(p)", str(path))
    ui.wait_open(page, "liens.pdf", e38_pdfs.PAGES)
    # step 67: a PDF opens on « Pages », the user chooses « Signets »
    page.get_by_role("tablist", name="Volet de navigation").get_by_role("tab", name="Signets", exact=True).click()


def tab(page, name: str):
    return page.get_by_role("tablist", name="Volet de navigation").get_by_role("tab", name=name, exact=True)


def tree(page):
    t = page.locator("#e38-marks").get_by_role("tree", name="Signets")
    expect(t).to_be_visible()
    return t


def item(page, title: str):
    return page.locator("#e38-marks li[role=treeitem]").filter(
        has=page.locator(":scope > .e38-row .e38-go", has_text=re.compile("^" + re.escape(title) + "$")))


def settled(page, want_page: int):
    page.wait_for_function("p => Editor.state.page === p", arg=want_page)
    page.wait_for_timeout(250)
    return page.evaluate(VIEW)


def go(page, title: str):
    page.locator("#e38-marks .e38-go").filter(has_text=re.compile("^" + re.escape(title) + "$")).click()


def pane_width(page) -> float:
    return page.locator("nav.thumbs").evaluate("n => n.getBoundingClientRect().width")


def test_a_document_with_bookmarks_opens_the_pane_on_signets(page, ui, tmp_path):
    """Since step 67 the pane opens on « Pages » (test_e67_volets point 7); « Signets » is one click away."""
    open_corpus(page, ui, tmp_path)
    expect(tab(page, "Signets")).to_have_attribute("aria-selected", "true")
    expect(tab(page, "Pages")).to_have_attribute("aria-selected", "false")
    tree(page)
    expect(page.locator("#thumbnails")).to_be_hidden()
    # back to the thumbnails, and again, by the tabs
    tab(page, "Pages").click()
    expect(page.locator("#thumbnails")).to_be_visible()
    expect(page.locator("#e38-marks")).to_be_hidden()
    tab(page, "Signets").click()
    tree(page)


def test_tree_of_three_levels_with_page_numbers_and_folds(page, ui, tmp_path):
    open_corpus(page, ui, tmp_path)
    t = tree(page)
    # every item, those under a folded one included (get_by_role leaves the hidden ones out)
    items = t.locator("li[role=treeitem]")
    expect(items).to_have_count(len(e38_pdfs.BOOKMARKS))
    levels = items.evaluate_all("els => els.map((e) => [Number(e.getAttribute('aria-level')), "
                                "e.querySelector(':scope > .e38-row .e38-go').textContent, "
                                "e.querySelector(':scope > .e38-row .e38-pg').textContent])")
    want = [[l, title, str(e["page"] + 1) if e["kind"] == "page" else ""] for l, title, e, _o in e38_pdfs.BOOKMARKS]
    assert levels == want
    folded = item(page, "Annexe repliée")
    expect(folded).to_have_attribute("aria-expanded", "false")
    expect(item(page, "Sous-annexe")).to_be_hidden()
    expect(item(page, "Introduction")).to_have_attribute("aria-expanded", "true")
    # the fold by its button, then by the keyboard
    folded.locator(":scope > .e38-row .e38-fold").click()
    expect(folded).to_have_attribute("aria-expanded", "true")
    expect(item(page, "Sous-annexe")).to_be_visible()
    expect(folded).to_be_focused()
    page.keyboard.press("ArrowLeft")
    expect(folded).to_have_attribute("aria-expanded", "false")
    page.keyboard.press("ArrowRight")
    expect(folded).to_have_attribute("aria-expanded", "true")
    page.keyboard.press("ArrowDown")
    expect(item(page, "Sous-annexe")).to_be_focused()
    # a fold is no click on the bookmark: the page did not change
    assert page.evaluate("Editor.state.page") == 0


def test_a_click_on_a_bookmark_goes_to_its_destination_and_the_pane_stays(page, ui, tmp_path):
    open_corpus(page, ui, tmp_path)
    tree(page)
    go(page, "Contexte")
    v = settled(page, 1)
    assert abs(v["y"] - 300) < 1.5 and abs(v["zoom"] - v["availW"] / 400) < 1e-3
    tree(page)
    go(page, "Détail é")
    v = settled(page, 5)
    assert abs(v["y"] - 100) < 1.5 or v["bottom"]
    # the keyboard follows the item that has the focus
    item(page, "Introduction").focus()
    page.keyboard.press("Enter")
    settled(page, 0)
    # and Précédent comes back from a bookmark as from a link
    page.keyboard.press("Alt+ArrowLeft")
    settled(page, 5)
    expect(tab(page, "Signets")).to_have_attribute("aria-selected", "true")


def test_the_bookmark_of_the_part_shown_is_marked_and_follows_the_scroll(page, ui, tmp_path):
    open_corpus(page, ui, tmp_path)
    tree(page)
    expect(item(page, "Introduction")).to_have_attribute("aria-current", "true")
    # the wheel down to page 3: the mark follows
    page.locator("#viewer").evaluate("""v => { const s = v.querySelector('.page-slot[data-page="2"]');
      v.scrollTop = s.offsetTop - parseFloat(getComputedStyle(v).paddingTop); }""")
    expect(item(page, "Page tournée")).to_have_attribute("aria-current", "true")
    expect(page.locator('#e38-marks [aria-current="true"]')).to_have_count(1)
    # under a folded item, the folded item is marked
    page.locator("#viewer").evaluate("""v => { const s = v.querySelector('.page-slot[data-page="4"]');
      v.scrollTop = s.offsetTop - parseFloat(getComputedStyle(v).paddingTop); }""")
    expect(item(page, "Annexe repliée")).to_have_attribute("aria-current", "true")


def test_bookmark_to_an_address_asks_and_one_that_launches_is_refused(page, ui, tmp_path, opened):
    open_corpus(page, ui, tmp_path)
    tree(page)
    go(page, "Site")
    dialog = page.get_by_role("dialog", name="Ouvrir cette adresse\u00a0?")
    expect(dialog).to_contain_text("Ouvrir https://exemple.org/ dans votre navigateur\u00a0?")
    dialog.get_by_role("button", name="Ouvrir").click()
    expect(page.locator("#messages")).to_contain_text("Adresse ouverte dans votre navigateur.")
    assert opened == ["https://exemple.org/"]
    go(page, "Programme")
    expect(page.locator("#messages")).to_contain_text("Ce lien lance un programme")
    go(page, "Perdu")
    expect(page.locator("#messages")).to_contain_text("Ce lien mène à une page qui n'existe pas.")
    assert opened == ["https://exemple.org/"]


def test_a_document_without_bookmark_opens_on_pages(page, ui):
    ui.open_bytes(page, "sans.pdf", e38_pdfs.no_bookmark_pdf())
    ui.wait_open(page, "sans.pdf", 2)
    expect(tab(page, "Pages")).to_have_attribute("aria-selected", "true")
    expect(page.locator("#thumbnails")).to_be_visible()
    tab(page, "Signets").click()
    expect(page.locator("#e38-marks")).to_have_text("Ce document n'a pas de signet.")
    expect(page.locator("#e38-marks").get_by_role("tree")).to_have_count(0)


def test_the_pane_hides_shows_and_takes_the_width_dragged(page, ui, tmp_path):
    open_corpus(page, ui, tmp_path)
    tree(page)
    toggle = page.get_by_role("button", name="Masquer le volet de navigation")
    expect(toggle).to_have_attribute("title", "Masquer le volet de navigation")
    before_viewer = page.locator("#viewer").evaluate("v => v.clientWidth")
    toggle.click()
    shown = page.get_by_role("button", name="Afficher le volet de navigation")
    expect(shown).to_have_attribute("title", "Afficher le volet de navigation")
    expect(shown).to_have_attribute("aria-expanded", "false")
    assert pane_width(page) < 1
    assert page.locator("#viewer").evaluate("v => v.clientWidth") > before_viewer + 100
    shown.click()
    tree(page)
    width = pane_width(page)
    # the grip on the right edge of the pane
    grip = page.get_by_role("separator", name="Largeur du volet de navigation")
    box = grip.bounding_box()
    x, y = box["x"] + box["width"] / 2, box["y"] + 200
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x + 60, y, steps=6)
    page.mouse.up()
    assert abs(pane_width(page) - (width + 60)) < 3
    # the keyboard too
    grip.focus()
    page.keyboard.press("ArrowLeft")
    assert abs(pane_width(page) - (width + 44)) < 3
    # the width is kept across the tabs, and a click on a thumbnail still shows its page
    tab(page, "Pages").click()
    assert abs(pane_width(page) - (width + 44)) < 3
    page.get_by_role("navigation", name="Vignettes des pages").get_by_role("button", name="Page 2", exact=True).click()
    settled(page, 1)


def test_the_table_of_structure_stays_as_it_was(page, ui, tmp_path):
    open_corpus(page, ui, tmp_path)
    ui.open_section(page, "Signets")
    rows = page.locator("#panel-structure .structure-section").filter(has_text="Signets").locator("li")
    expect(rows).to_have_count(len(e38_pdfs.BOOKMARKS))
    expect(rows.first).to_have_text("Introduction, page 1")
    expect(rows.nth(6)).to_have_text("Site, adresse web : https://exemple.org/")


def _samples() -> list[Path]:
    files = sorted(SAMPLES.glob("*.pdf")) if SAMPLES.is_dir() else []
    if not files:
        pytest.skip("echantillons/liens/ is empty")
    return files


def test_human_pdf_every_bookmark_leads_to_its_page(page, ui):
    for path in _samples():
        doc = pymupdf.open(path)
        toc = doc.get_toc(simple=False)
        count = doc.page_count
        doc.close()
        page.evaluate("p => Editor._openPath(p)", str(path))
        ui.wait_open(page, path.name, count)
        expect(tab(page, "Pages")).to_have_attribute("aria-selected", "true")  # step 67
        tab(page, "Signets").click()
        t = tree(page)
        expect(t.locator("li[role=treeitem]")).to_have_count(len(toc))
        rows = page.locator("#e38-marks .e38-row")
        for n, (_level, title, target, *_rest) in enumerate(toc):
            assert rows.nth(n).locator(".e38-go").text_content() == title
            if target < 1:
                continue
            assert rows.nth(n).locator(".e38-pg").text_content() == str(target)
            rows.nth(n).click()
            settled(page, target - 1)

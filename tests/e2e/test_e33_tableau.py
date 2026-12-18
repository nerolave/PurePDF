"""Step 33, recette T1 to T4 (and the scanned table of 6 bis): the copy of a table.

« Copier le tableau », and a selection over cells, put two forms in the real clipboard of
the browser of the test: text (a tab between cells, a new line between rows) and an HTML
table. « Enregistrer le tableau en CSV… » downloads a CSV in UTF-8 with BOM, « ; » between
cells. The rows copied are compared with those of the table drawn (tests/fixtures/e33_pdfs.py).
"""

from __future__ import annotations

import re

import pytest
from playwright.sync_api import expect

from fixtures import e33_pdfs as F

# a point in the middle of the first cell of each table of the corpus (points of the page)
IN_TABLE = (120, 111)


def plain(rows) -> str:
    return "\n".join("\t".join("" if c is None else c.replace("\n", " ") for c in row) for row in rows)


def html_rows(html: str) -> list[list[str]]:
    rows = re.findall(r"<tr>(.*?)</tr>", html, flags=re.S)
    return [[re.sub(r"<br>", "\n", c) for c in re.findall(r"<td[^>]*>(.*?)</td>", row, flags=re.S)] for row in rows]


def copy_table(page, n: int = 0, at=IN_TABLE) -> dict:
    F.clear_clipboard(page)
    page.wait_for_function("n => document.querySelector('.page-slot[data-page=\"' + n + '\"]')", arg=n)
    # under load the menu is sometimes drawn again between the check and the click, and the entry
    # leaves the page: the menu is then opened again (whole suite of step 54, 2026-12-01)
    for attempt in range(3):
        F.right_click(page, n, *at)
        expect(F.menu(page).get_by_role("menuitem", name="Copier le tableau")).to_be_visible()
        try:
            F.menu(page).get_by_role("menuitem", name="Copier le tableau").click(timeout=3000)
            break
        except Exception:
            if attempt == 2:
                raise
            page.keyboard.press("Escape")
    got = F.read_clipboard(page, "text/plain")
    expect(page.get_by_text("Tableau copié.").first).to_be_visible()
    return got


@pytest.mark.parametrize("kind", ["lined", "nolines", "empty", "wrapped"])
def test_copier_le_tableau_gives_text_and_html(page, server, kind):
    """T1, T2, T4: a table with lines, without lines, with empty cells, with a cell of two
    lines: tabs and new lines in the text (an empty cell keeps its place, a new line in a cell
    opens no row), the same rows in the HTML table."""
    F.open_pdf(page, server, F.table_pdf(kind), kind + ".pdf", 1)
    rows = F.TABLES[kind][0]
    got = copy_table(page)
    assert got["text/plain"] == plain(rows)
    assert "<table" in got["text/html"]
    assert html_rows(got["text/html"]) == [["" if c is None else c for c in row] for row in rows]


def test_a_merged_cell_is_written_once(page, server):
    """T2: the merged cell is one <td colspan="2">; in the text, its covered place stays empty."""
    F.open_pdf(page, server, F.table_pdf("merged"), "fusion.pdf", 1)
    got = copy_table(page)
    assert got["text/plain"] == plain(F.MERGED)
    assert re.search(r'<td colspan="2">Fusion large</td>', got["text/html"])
    assert got["text/html"].count("Fusion large") == 1
    assert html_rows(got["text/html"])[0] == ["Titre", "Fusion large"]


def test_a_table_over_two_pages_is_copied_page_by_page(page, server):
    """T4: each page has its part of the table."""
    F.open_pdf(page, server, F.table_pdf("two_pages"), "deux.pdf", 2)
    assert copy_table(page, 0)["text/plain"] == plain(F.FIRST_HALF)
    page.locator('.page-slot[data-page="1"]').scroll_into_view_if_needed()
    F.wait_layer(page, 1)
    assert copy_table(page, 1)["text/plain"] == plain(F.SECOND_HALF)


def test_a_selection_over_cells_copies_a_table(page, server):
    """T2: a drag of the mouse over cells, then Ctrl+C: the clipboard holds the cells covered
    as a table (text with tabs and HTML), not words in a line."""
    F.open_pdf(page, server, F.table_pdf("lined"), "tableau.pdf", 1)
    page.wait_for_function("() => true")
    words = F.words(page)
    # the tables of the page are read once the scroll rests: wait for them, as a user does
    page.wait_for_timeout(600)
    F.clear_clipboard(page)
    F.drag_select(page, words.filter(has_text="Nom").first, words.filter(has_text="Lyon").first)
    page.keyboard.press("Control+c")
    got = F.read_clipboard(page, "text/html")
    assert got["text/plain"] == plain(F.LINED)
    assert html_rows(got["text/html"]) == F.LINED


def test_the_table_is_downloaded_as_csv_in_the_browser(page, server):
    """T3: « Enregistrer le tableau en CSV… » downloads <nom>_page1_tableau1.csv, UTF-8 with BOM."""
    F.open_pdf(page, server, F.table_pdf("empty"), "prix.pdf", 1)
    F.right_click(page, 0, *IN_TABLE)
    with page.expect_download() as info:
        F.menu(page).get_by_role("menuitem", name="Enregistrer le tableau en CSV…").click()
    download = info.value
    assert download.suggested_filename == "prix_page1_tableau1.csv"
    data = open(download.path(), "rb").read()
    assert data.startswith(b"\xef\xbb\xbf")
    assert data[3:].decode("utf-8").split("\r\n")[:3] == ["Produit;Prix;Remarque", "Pomme;;bio", "Poire;2,50;"]


def test_outside_a_table_the_menu_has_no_table_entry(page, server):
    F.open_pdf(page, server, F.table_pdf("lined"), "tableau.pdf", 1)
    F.right_click(page, 0, 300, 600)
    assert F.menu_items(page) == ["Copier tout le texte du document"]


def test_a_scanned_paragraph_and_table_are_copied_without_a_gesture(make_page, server, monkeypatch):
    """6 bis: a scan is read by the OCR from its opening, no gesture: « Lecture du texte de la
    page N… » says it; then its paragraph copies by Ctrl+A and Ctrl+C, its table by « Copier le
    tableau ». The document is not modified and nothing is to undo."""
    from app.engine import ocr
    from fixtures import e05_pdfs

    folder = e05_pdfs.tessdata_dir()
    if folder is None:
        pytest.skip("no tessdata folder with fra and eng above tests/ (as the tests of step 05)")
    monkeypatch.setenv(ocr.ENV, str(folder))
    page = make_page(server)
    page.evaluate("""() => { window.__readingSaid = [];
        new MutationObserver(() => { const n = document.getElementById('sel-reading');
          if (n && !n.hidden && n.textContent) window.__readingSaid.push(n.textContent); })
        .observe(document.body, {subtree: true, childList: true, characterData: true, attributes: true}); }""")
    F.grant_clipboard(page, server)
    with page.expect_file_chooser() as chooser:
        page.get_by_role("button", name="Ouvrir", exact=True).click()
    chooser.value.set_files(files=[{"name": "scan.pdf", "mimeType": "application/pdf", "buffer": F.scan_pdf(2)}])
    expect(page.locator("#doc-name")).to_have_text("scan.pdf")
    expect(F.words(page).filter(has_text="Compte").first).to_be_attached(timeout=60000)
    said = page.evaluate("window.__readingSaid")
    assert "Lecture du texte de la page 1…" in said
    F.clear_clipboard(page)
    page.locator("#viewer").click(position={"x": 5, "y": 5})
    page.keyboard.press("Control+a")
    page.wait_for_function("!window.getSelection().isCollapsed")
    page.keyboard.press("Control+c")
    lines = F.read_clipboard(page, "text/plain")["text/plain"].split("\n")
    for line in F.SCAN_PARAGRAPH:
        assert line in lines
    page.mouse.click(1, 1)
    got = copy_table(page, 0, (147, 216))
    assert got["text/plain"] == plain(F.SCAN_TABLE)
    assert html_rows(got["text/html"]) == F.SCAN_TABLE
    # the second page is read next, without a gesture either
    page.wait_for_function("() => window.__readingSaid.includes('Lecture du texte de la page 2…')", timeout=60000)
    expect(page.locator("#sel-reading")).to_be_hidden(timeout=60000)
    expect(page.locator("#doc-modified")).to_be_hidden()
    expect(page.get_by_role("button", name="Annuler", exact=True)).to_be_disabled()

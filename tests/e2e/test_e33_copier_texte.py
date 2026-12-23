"""Step 33, recette points 4 to 7 bis: the text layer of the page and the copy of its text.

Each test copies through the gestures of a user (a drag of the mouse, Ctrl+C, Ctrl+A, the
menu of the right click) and reads the real clipboard of the browser of the test
(navigator.clipboard.read, permissions granted): never a variable of the page. The text
expected is the one PyMuPDF reads in the same file (the corpus of tests/fixtures/e33_pdfs.py).
"""

from __future__ import annotations

import pymupdf
import pytest
from playwright.sync_api import expect

from fixtures import e33_pdfs as F

FLAGS = pymupdf.TEXT_PRESERVE_WHITESPACE | pymupdf.TEXT_MEDIABOX_CLIP | pymupdf.TEXT_CID_FOR_UNKNOWN_UNICODE


def pymupdf_lines(data: bytes, n: int = 0) -> list[str]:
    """The lines of page ``n`` as PyMuPDF reads them, words separated by one space."""
    with pymupdf.open("pdf", data) as doc:
        text = doc[n].get_text("text", flags=FLAGS)
    return [" ".join(line.split()) for line in text.splitlines() if line.strip()]


def copy_page_by_keys(page) -> str:
    """Ctrl+A then Ctrl+C on the page shown; the text of the clipboard."""
    F.clear_clipboard(page)
    page.locator("#viewer").click(position={"x": 5, "y": 5})
    page.keyboard.press("Control+a")
    page.wait_for_function("!window.getSelection().isCollapsed")
    page.keyboard.press("Control+c")
    return F.read_clipboard(page, "text/plain")["text/plain"]


def test_drag_then_ctrl_c_copies_the_words_in_reading_order(page, server):
    """Point 4 and 5: a drag over two lines selects their words; Ctrl+C copies them with one
    space between words, a new line between lines, accents and the ligature ﬁ as letters."""
    data = F.fonts_pdf()
    F.open_pdf(page, server, data, "polices.pdf", 1)
    words = F.words(page)
    expect(words.first).to_have_text("Facture")
    first = words.filter(has_text="Facture").first
    last = words.filter(has_text="Times").first
    F.clear_clipboard(page)
    F.drag_select(page, first, last)
    page.keyboard.press("Control+c")
    text = F.read_clipboard(page, "text/plain")["text/plain"]
    assert text == "Facture numéro 2026 réglée\nÉcrit en Times"


@pytest.mark.parametrize("builder", ["fonts_pdf", "type3_pdf", "turned_texts_pdf", "form_pdf"])
def test_every_text_of_the_corpus_is_copied_as_pymupdf_reads_it(page, server, builder):
    """Point 6: texts in every font (Type 3 with and without glyph names, Arial with a
    ligature), rotated and vertical texts, values of fields and a visible annotation: Ctrl+A
    then Ctrl+C give the lines PyMuPDF reads in the same file."""
    data = getattr(F, builder)()
    F.open_pdf(page, server, data, builder + ".pdf", 1)
    text = copy_page_by_keys(page)
    assert [" ".join(line.split()) for line in text.split("\n") if line.strip()] == pymupdf_lines(data)
    if builder == "fonts_pdf":
        assert "ﬁ" not in text and "fi" in text
    if builder == "form_pdf":
        assert "Dupont" in text and "Saint-Étienne" in text and "Note visible sur la page" in text


def test_the_layer_follows_zoom_and_a_turned_page(page, server):
    """Point 4: at another zoom and on a page turned by /Rotate, the word under the mouse is
    still the word of the image: a drag over it copies it."""
    data = F.turned_page_pdf()
    F.open_pdf(page, server, data, "tournee.pdf", 2)
    page.get_by_role("button", name="Zoom avant").click()
    F.wait_layer(page, 0)
    word = F.words(page).filter(has_text="numéro").first
    word.scroll_into_view_if_needed()
    box = word.bounding_box()
    # the page is turned by 90 degrees: the line goes down the screen
    assert box["height"] > box["width"]
    F.clear_clipboard(page)
    # the mouse at the point of the word: the words take no pointer, the page image is under it
    page.mouse.dblclick(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    page.keyboard.press("Control+c")
    assert F.read_clipboard(page, "text/plain")["text/plain"] == "numéro"


def test_a_new_revision_gives_a_new_layer(page, server):
    """Point 4: an operation that changes the page (rotation of the page) lays the layer of the
    new revision; its text is still copied."""
    data = F.fonts_pdf()
    F.open_pdf(page, server, data, "polices.pdf", 1)
    rev = page.evaluate("Editor.state.doc.revision")
    page.get_by_role("navigation", name="Tâches").get_by_role("button", name="Pages", exact=True).click()
    page.get_by_role("button", name="Tourner à droite", exact=True).click()
    page.wait_for_function("r => Editor.state.doc.revision !== r", arg=rev)
    F.wait_layer(page, 0)
    page.keyboard.press("Escape")
    text = copy_page_by_keys(page)
    assert text.split("\n")[0] == "Facture numéro 2026 réglée"


def test_continuous_scroll_lays_the_layer_of_the_other_pages(page, server):
    """Point 4: the page under the current one, reached by the scroll, gets its layer too."""
    data = F.turned_page_pdf()
    F.open_pdf(page, server, data, "tournee.pdf", 2)
    page.locator('.page-slot[data-page="1"]').scroll_into_view_if_needed()
    F.wait_layer(page, 1)
    expect(F.words(page, 1).first).to_have_text("Page")


def test_ctrl_a_selects_the_page_shown_and_the_menu_copies_the_whole_document(page, server):
    """Point 7: Ctrl+A selects the text of the page shown only; « Copier tout le texte du
    document » copies every page in order, an empty line between pages."""
    data = F.turned_page_pdf()
    F.open_pdf(page, server, data, "tournee.pdf", 2)
    assert copy_page_by_keys(page) == "Page tournée numéro 1\nDeuxième ligne de la page"
    page.mouse.click(1, 1)  # nothing selected any more
    F.clear_clipboard(page)
    F.right_click(page, 0, 500, 450)  # the page is turned: 842 wide, 595 high, no text there
    assert F.menu_items(page) == ["Copier tout le texte du document"]
    F.menu(page).get_by_role("menuitem", name="Copier tout le texte du document").click()
    assert F.read_clipboard(page, "text/plain")["text/plain"] == (
        "Page tournée numéro 1\nDeuxième ligne de la page\n\nPage tournée numéro 2\nDeuxième ligne de la page")
    expect(page.locator("#messages").get_by_text("Tout le texte du document est copié.")).to_be_visible()


def test_copier_of_the_menu_copies_the_selection(page, server):
    """Point 5: « Copier » of the menu on a selection copies it, as Ctrl+C does."""
    F.open_pdf(page, server, F.fonts_pdf(), "polices.pdf", 1)
    words = F.words(page)
    F.drag_select(page, words.filter(has_text="Facture").first, words.filter(has_text="2026").first)
    F.clear_clipboard(page)
    box = words.filter(has_text="numéro").first.bounding_box()
    page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2, button="right")
    expect(F.menu(page)).to_be_visible()
    assert F.menu_items(page)[0] == "Copier"
    F.menu(page).get_by_role("menuitem", name="Copier", exact=True).click()
    assert F.read_clipboard(page, "text/plain")["text/plain"] == "Facture numéro 2026"


def test_a_document_that_forbids_copying_is_copied(page, server):
    """Point 7 bis: the permissions of the file forbid copying; its text is copied anyway."""
    data = F.no_copy_pdf()
    with pymupdf.open("pdf", data) as doc:
        assert not doc.permissions & pymupdf.PDF_PERM_COPY
    F.open_pdf(page, server, data, "interdit.pdf", 1)
    assert copy_page_by_keys(page) == "Copie interdite mais permise ici"


def test_a_text_of_texte_is_copied(page, server):
    """Point 6: a text added by « Texte » is in the layer and copied with the page."""
    F.open_pdf(page, server, F.fonts_pdf(), "polices.pdf", 1)
    page.evaluate("(b) => Editor.api('/api/textlayer/add', {json: b}).then(() => Editor.refresh())",
                  {"page": 0, "x": 72, "y": 520, "text": "Ajouté par Texte", "font": "helv", "size": 18,
                   "color": "#c81e1e"})
    page.wait_for_function("Editor.state.doc.revision > 0")
    F.wait_layer(page, 0)
    assert "Ajouté par Texte" in copy_page_by_keys(page).split("\n")


def test_a_scan_is_copied_after_its_ocr(make_page, server, monkeypatch, ui):
    """Point 6: a scan has nothing to select; after « Reconnaissance Textuelle du document (OCR) » its words are
    copied."""
    from app.engine import ocr
    from fixtures import e05_pdfs

    folder = e05_pdfs.tessdata_dir()
    if folder is None:
        pytest.skip("no tessdata folder with fra and eng above tests/")
    monkeypatch.setenv(ocr.ENV, str(folder))
    page = make_page(server)  # the page reads the languages of the OCR when it loads
    F.open_pdf(page, server, e05_pdfs.gray_png_pdf(), "scan.pdf", 1)
    expect(F.words(page)).to_have_count(0)
    rev = page.evaluate("Editor.state.doc.revision")
    ui.command(page, "Reconnaissance Textuelle du document (OCR)").click()
    page.wait_for_function("r => Editor.state.doc.revision !== r", arg=rev, timeout=60000)
    F.wait_layer(page, 0)
    page.keyboard.press("Escape")
    text = copy_page_by_keys(page)
    for line in e05_pdfs.FRENCH:
        assert line in text.split("\n")

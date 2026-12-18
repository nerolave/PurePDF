"""Step 35, the page: scanned pages found at the opening, « Rendre le texte modifiable », the
text tools on a scan (recipe, points 1, 2, 3, 6 and 8)."""

from __future__ import annotations

import time

import pymupdf
import pytest
from playwright.sync_api import expect

from app.engine import document, ocr, scanedit
from fixtures import e05_pdfs, e35_pdfs


@pytest.fixture
def scan_page(monkeypatch, make_page, server):
    found = e05_pdfs.tessdata_dir()
    assert found is not None, "no tessdata folder with fra and eng above tests/"
    monkeypatch.setenv(ocr.ENV, str(found))
    return make_page(server)


@pytest.fixture(scope="module")
def letter() -> e35_pdfs.Scan:
    return e35_pdfs.letter(300)


def three_scans() -> bytes:
    """Three pages: the letter twice around the invoice."""
    out = pymupdf.open()
    for scan in (e35_pdfs.letter(200), e35_pdfs.invoice(200), e35_pdfs.letter(200)):
        out.insert_pdf(pymupdf.open("pdf", scan.data))
    return out.tobytes()


def open_pdf(page, ui, name, data, pages=1):
    ui.open_bytes(page, name, data)
    ui.wait_open(page, name, pages)
    page.wait_for_function("document.getElementById('page-image').complete")


def lead(page):
    return page.locator("#scanedit-lead")


def click_at(page, x, y):
    """Click the displayed page at the point (x, y) of the page, in points."""
    img = page.locator("#page-image")
    width = page.evaluate("Editor.state.doc.pages[Editor.state.page].width")
    scale = img.bounding_box()["width"] / width
    img.click(position={"x": x * scale, "y": y * scale})


def start_of(scan, text):
    """The start of the baseline of the line ``text`` of a scan of the corpus."""
    return next(p for t, p in scan.lines if t == text)


def visible_words(n=0) -> list:
    with document.locked() as doc:
        return [s for s in doc[n].get_texttrace() if s["type"] != 3 and s["opacity"] > 0]


# ---- point 1: the scanned pages, said in the head of « Corriger » --------------------------------

def test_scan_announced_in_the_head_of_corriger(scan_page, ui, letter):
    page = scan_page
    open_pdf(page, ui, "lettre.pdf", letter.data)
    ui.open_task(page, "Corriger")
    expect(lead(page)).to_be_visible()
    expect(page.locator("#scanedit-count")).to_have_text("Ce PDF contient 1 page scannée.")
    expect(page.get_by_role("button", name="Rendre le texte modifiable", exact=True)).to_be_enabled()
    # at the head of the panel, above the commands of the task
    lead_box = lead(page).bounding_box()
    first = ui.command(page, "Corriger le texte").bounding_box()
    assert lead_box["y"] < first["y"]


def test_software_pdf_shows_nothing_more(scan_page, ui):
    page = scan_page
    open_pdf(page, ui, "logiciel.pdf", e05_pdfs.software_pdf())
    ui.open_task(page, "Corriger")
    page.evaluate("window.EditorScanEdit.known()")
    expect(lead(page)).to_be_hidden()


def test_three_scans_counted(scan_page, ui):
    page = scan_page
    open_pdf(page, ui, "trois.pdf", three_scans(), pages=3)
    ui.open_task(page, "Corriger")
    expect(page.locator("#scanedit-count")).to_have_text("Ce PDF contient 3 pages scannées.")


# ---- points 3 and 6: the conversion, one step to undo -------------------------------------------

def test_convert_the_displayed_page_then_undo(scan_page, ui, letter):
    page = scan_page
    open_pdf(page, ui, "lettre.pdf", letter.data)
    ui.open_task(page, "Corriger")
    page.get_by_role("button", name="Rendre le texte modifiable", exact=True).click()
    dialog = page.locator("#scanedit-dialog")
    expect(dialog).to_be_visible()
    expect(dialog.get_by_role("radio", name="La page affichée (page 1)")).to_be_checked()
    expect(dialog).to_contain_text("police de remplacement")
    dialog.get_by_role("button", name="Rendre le texte modifiable", exact=True).click()
    expect(page.locator(".message.success").last).to_contain_text("Texte rendu modifiable sur 1 page", timeout=60000)
    assert len(visible_words()) > 10
    expect(lead(page)).to_be_hidden()  # the page is no scan any more
    assert page.evaluate("Editor.state.doc.undo_label") == "Rendre le texte modifiable"
    page.locator("#btn-undo").click()
    expect(page.locator(".message.info").last).to_have_text("Opération annulée : rendre le texte modifiable.")
    expect(page.locator("#scanedit-count")).to_have_text("Ce PDF contient 1 page scannée.")
    assert visible_words() == []


def test_progress_page_by_page_and_stop_leaves_nothing(scan_page, ui):
    page = scan_page
    open_pdf(page, ui, "trois.pdf", three_scans(), pages=3)
    revision = page.evaluate("Editor.state.doc.revision")
    ui.open_task(page, "Corriger")
    page.get_by_role("button", name="Rendre le texte modifiable", exact=True).click()
    dialog = page.locator("#scanedit-dialog")
    dialog.get_by_role("radio", name="Toutes les pages scannées (3)").check()
    dialog.get_by_role("button", name="Rendre le texte modifiable", exact=True).click()
    status = page.locator("#scanedit-status")
    expect(status).to_have_text("Conversion de la page 1 (1 sur 3)…")
    expect(page.locator("#scanedit-progress")).to_be_visible()
    # page by page: the second page under way once the first is done
    expect(status).to_have_text("Conversion de la page 2 (2 sur 3)…", timeout=30000)
    assert page.locator("#scanedit-progress").evaluate("(b) => [b.value, b.max]") == [1, 3]
    # the editor is not frozen: a reading of the document answers at once meanwhile
    t0 = time.monotonic()
    page.evaluate("Editor.api('/api/document')")
    assert time.monotonic() - t0 < 1.5
    page.get_by_role("button", name="Arrêter", exact=True).click()
    expect(page.locator(".message.info").last).to_have_text("Conversion arrêtée\u00a0: le document n'a pas changé.")
    assert page.evaluate("Editor.state.doc.revision") == revision
    assert page.evaluate("Editor.state.doc.can_undo") is False
    assert visible_words(0) == [] and visible_words(1) == [] and visible_words(2) == []


def test_a_change_waits_while_converting(scan_page, ui):
    page = scan_page
    open_pdf(page, ui, "trois.pdf", three_scans(), pages=3)
    ui.open_task(page, "Corriger")
    page.get_by_role("button", name="Rendre le texte modifiable", exact=True).click()
    dialog = page.locator("#scanedit-dialog")
    dialog.get_by_role("radio", name="Toutes les pages scannées (3)").check()
    dialog.get_by_role("button", name="Rendre le texte modifiable", exact=True).click()
    expect(page.locator("#scanedit-status")).to_be_visible()
    code = page.evaluate("""async () => {
        try { await Editor.api('/api/pages/rotate', {json: {pages: [0], delta: 90}}); return 'done'; }
        catch (e) { return e.code; } }""")
    assert code == "input_kept"
    expect(page.locator(".message.warning").last).to_contain_text("Conversion en cours")
    # the readings of the photo of the invoice are no words: they are not counted as words left
    # in the image (a real word left there would be, in a warning that says so)
    end = page.locator(".message").filter(has_text="Texte rendu modifiable sur 3 pages")
    expect(end).to_have_count(1, timeout=60000)
    text = end.text_content()
    # one real word at most (a punctuation sign of the invoice may stay); never the readings of
    # the photo, several, which would say « N mots mal lus restent »
    assert "mots mal lus restent" not in text, text


# ---- points 2 and 8: a text tool on a scan proposes both ways ---------------------------------------

def test_paragraph_tool_on_a_scan_proposes_then_opens_the_zone(scan_page, ui, letter):
    page = scan_page
    open_pdf(page, ui, "lettre.pdf", letter.data)
    ui.click_command(page, "Modifier le paragraphe")
    x, y = start_of(letter, "Je vous confirme par la présente notre rendez-vous du mardi")
    click_at(page, x + 30, y - 3)
    ask = page.locator("#scanedit-propose")
    expect(ask).to_be_visible()
    expect(ask).to_contain_text("Cette page est un scan. Rendre son texte modifiable\u00a0?")
    expect(ask.get_by_role("button", name="Corriger le scan")).to_have_accessible_description(
        "Remplace un seul mot dans l'image en gardant l'allure exacte du scan\u00a0: le plus fidèle pour changer un mot.")
    ask.get_by_role("button", name="Rendre le texte modifiable").click()
    zone = page.locator(".e07-zone")
    expect(zone).to_be_visible(timeout=30000)
    expect(zone).to_contain_text("Je vous confirme par la présente")


def test_line_tool_proposal_closed_does_nothing(scan_page, ui, letter):
    page = scan_page
    open_pdf(page, ui, "lettre.pdf", letter.data)
    ui.click_command(page, "Modifier la ligne")
    x, y = start_of(letter, "Madame, Monsieur,")
    click_at(page, x + 10, y - 3)
    ask = page.locator("#scanedit-propose")
    expect(ask).to_be_visible()
    ask.get_by_role("button", name="Fermer").last.click()
    expect(ask).to_be_hidden()
    assert page.evaluate("Editor.state.doc.can_undo") is False
    expect(page.locator(".e07-zone")).to_have_count(0)


def test_word_tool_on_an_unread_scan_proposes_corriger_le_scan(scan_page, ui, letter):
    page = scan_page
    open_pdf(page, ui, "lettre.pdf", letter.data)
    ui.click_command(page, "Corriger le texte")
    x, y = start_of(letter, "Madame, Monsieur,")
    click_at(page, x + 15, y - 3)
    ask = page.locator("#scanedit-propose")
    expect(ask).to_be_visible()
    ask.get_by_role("button", name="Corriger le scan").click()
    # the page is read for that word, the tool « Corriger le scan » takes it
    expect(page.get_by_label("Texte corrigé")).to_have_value("Madame,", timeout=30000)
    expect(ui.command(page, "Corriger le scan")).to_have_attribute("aria-pressed", "true")
    assert visible_words() == []  # nothing converted

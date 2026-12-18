"""Step 35, point 9 of the recipe from end to end: a scanned letter made editable, then its
words, lines and paragraphs changed by the text tools as on a PDF of a program; the paragraph
changed, validated, saved, and the file opened again shows it changed."""

from __future__ import annotations

import pymupdf
import pytest
from playwright.sync_api import expect

from app.engine import document, ocr
from fixtures import e05_pdfs, e35_pdfs

BODY = "Je vous confirme par la présente notre rendez-vous du mardi"


@pytest.fixture
def scan_page(monkeypatch, make_page, server):
    found = e05_pdfs.tessdata_dir()
    assert found is not None, "no tessdata folder with fra and eng above tests/"
    monkeypatch.setenv(ocr.ENV, str(found))
    return make_page(server)


def open_and_convert(page, ui, scan):
    ui.open_bytes(page, "lettre.pdf", scan.data)
    ui.wait_open(page, "lettre.pdf", 1)
    page.wait_for_function("document.getElementById('page-image').complete")
    ui.open_task(page, "Corriger")
    page.get_by_role("button", name="Rendre le texte modifiable", exact=True).click()
    page.locator("#scanedit-dialog").get_by_role("button", name="Rendre le texte modifiable", exact=True).click()
    expect(page.locator(".message.success").last).to_contain_text("Texte rendu modifiable sur 1 page", timeout=60000)


def analysis(page):
    return page.evaluate("Editor.api('/api/richtext/analyze', {json: {page: Editor.state.page}})")


def at(page, rect, fx=0.5, fy=0.5):
    box = page.locator("#page-image").bounding_box()
    width = page.evaluate("Editor.state.doc.pages[Editor.state.page].width")
    s = box["width"] / width
    return {"x": (rect[0] + fx * (rect[2] - rect[0])) * s, "y": (rect[1] + fy * (rect[3] - rect[1])) * s}


def tool(page, ui, name):
    button = ui.command(page, name)
    button.click()
    expect(button).to_have_attribute("aria-pressed", "true")
    return button


def test_paragraph_of_a_scanned_letter_changed_saved_and_read_again(scan_page, ui, tmp_path):
    page = scan_page
    open_and_convert(page, ui, e35_pdfs.letter(300))
    body = next(b for b in analysis(page)["blocks"] if b["text"].startswith(BODY))
    assert not body["scan"] and body["editable"]
    tool(page, ui, "Modifier le paragraphe")
    page.locator("#page-image").click(position=at(page, body["display_rect"]))
    zone = page.locator(".e07-zone")
    expect(zone).to_be_visible()
    expect(zone).to_contain_text(BODY)
    zone.click()
    page.keyboard.press("Control+a")
    page.keyboard.type("Le rendez-vous est reporté au jeudi suivant, même heure.")
    page.keyboard.press("Control+Enter")
    expect(zone).to_have_count(0)
    expect(page.locator(".message.success").last).to_have_text("Paragraphe modifié.")
    target = tmp_path / "lettre-modifiee.pdf"
    page.locator("#btn-save-menu").click()
    page.get_by_role("menuitem", name="Enregistrer sous").click()
    page.get_by_label("Chemin du fichier").fill(str(target))
    page.get_by_role("dialog", name="Enregistrer sous").get_by_role("button", name="Valider").click()
    expect(page.locator(".message.success").last).to_contain_text("Document enregistré")
    text = " ".join(pymupdf.open(target)[0].get_text().replace("\xa0", " ").split())
    assert "Le rendez-vous est reporté au jeudi suivant, même heure." in text
    assert "examinerons" not in text and "Madame, Monsieur," in text
    # the file opened again in the editor shows the paragraph changed, as text of a program
    ui.open_bytes(page, "relu.pdf", target.read_bytes())
    ui.wait_open(page, "relu.pdf", 1)
    again = [b["text"] for b in analysis(page)["blocks"]]
    assert "Le rendez-vous est reporté au jeudi suivant, même heure." in again
    ui.open_task(page, "Corriger")
    page.evaluate("window.EditorScanEdit.known()")
    expect(page.locator("#scanedit-lead")).to_be_hidden()


def test_line_and_word_tools_after_the_conversion(scan_page, ui):
    page = scan_page
    open_and_convert(page, ui, e35_pdfs.letter(300))
    blocks = analysis(page)["blocks"]
    line = next(ln for b in blocks for ln in b["lines"] if ln["text"].startswith("Madame, Monsieur,"))
    tool(page, ui, "Modifier la ligne")
    page.locator("#page-image").click(position=at(page, line["display_rect"]))
    zone = page.locator(".e07-zone")
    expect(zone).to_have_text("Madame, Monsieur,")
    zone.click()
    page.keyboard.press("Control+a")
    page.keyboard.type("Cher client,")
    page.keyboard.press("Control+Enter")
    expect(zone).to_have_count(0)
    assert any(ln["text"] == "Cher client," for b in analysis(page)["blocks"] for ln in b["lines"])
    # « Corriger le texte » on a word of the converted page: the word tool of a program PDF,
    # no question about a scan any more
    tool(page, ui, "Corriger le texte")
    with document.locked() as doc:
        w = next(w for w in doc[0].get_text("words") if w[4] == "devis")
    page.locator("#page-image").click(position=at(page, w[:4]))
    field = page.get_by_label("Nouveau texte")
    expect(field).to_have_value("devis")
    expect(page.locator("#scanedit-propose")).to_be_hidden()
    field.fill("bon")
    field.press("Enter")
    expect(page.locator(".message.success").last).to_contain_text("Texte remplacé")
    with document.locked() as doc:
        words = [x[4] for x in doc[0].get_text("words")]
    assert "bon" in words and "devis" not in words

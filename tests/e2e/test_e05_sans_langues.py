"""Step 05, the page without language files: button disabled, the reason said (recipe 3)."""

from __future__ import annotations

from playwright.sync_api import expect

from app.engine import document, ocr
from fixtures import e05_pdfs


def test_without_languages_button_disabled_and_explained(monkeypatch, tmp_path, make_page, server, ui):
    monkeypatch.setenv(ocr.ENV, str(tmp_path))  # an empty folder
    page = make_page(server)
    ui.open_bytes(page, "g.pdf", e05_pdfs.gray_png_pdf())
    ui.wait_open(page, "g.pdf", 1)
    button = ui.command(page, "Reconnaissance Textuelle du document (OCR)")
    expect(button).to_be_disabled()
    reason = ("La reconnaissance du texte n'est pas disponible\u00a0: il manque les fichiers de langue "
              f"fra.traineddata et eng.traineddata. Copiez-les dans le dossier « {tmp_path} », "
              "puis relancez PurePDF.")
    expect(button).to_have_attribute("title", reason)
    expect(page.locator("#ocr-note")).to_have_text(reason)
    expect(page.locator("#ocr-note")).to_be_visible()
    tool = ui.command(page, "Corriger le scan")
    tool.click()
    expect(page.locator(".message.warning").last).to_have_text(reason)
    expect(tool).to_have_attribute("aria-pressed", "false")
    # a direct call is refused by its code, the document unchanged
    reply = page.evaluate("""() => Editor.api('/api/ocr/recognise', {json: {}, quiet: true})
        .then(() => null, (e) => e.code)""")
    assert reply == "ocr_unavailable"
    with document.locked() as doc:
        assert doc[0].get_text() == ""
    expect(page.locator("#doc-modified")).to_be_hidden()


def test_with_languages_no_note(monkeypatch, make_page, server, ui):
    found = e05_pdfs.tessdata_dir()
    assert found is not None, "no tessdata folder with fra and eng above tests/"
    monkeypatch.setenv(ocr.ENV, str(found))
    page = make_page(server)
    ui.open_bytes(page, "g.pdf", e05_pdfs.gray_png_pdf())
    ui.wait_open(page, "g.pdf", 1)
    expect(ui.command(page, "Reconnaissance Textuelle du document (OCR)")).to_be_enabled()
    expect(page.locator("#ocr-note")).to_be_hidden()
    expect(page.locator("#panel-ocr")).to_be_hidden()

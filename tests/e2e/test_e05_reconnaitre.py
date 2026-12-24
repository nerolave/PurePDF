"""Step 05, the page: "Reconnaissance Textuelle du document (OCR)" (recipe 4, 7, 15, 17)."""

from __future__ import annotations

import re
import time

import pytest
from playwright.sync_api import expect

from app.engine import document, ocr
from fixtures import e05_pdfs

# the message of a reading under way (fix ocr-progression): « en cours… », then its share
RUNNING = re.compile(r"^Reconnaissance du texte en cours(…|\u00a0: \d+\u00a0%, \d+ pages? sur \d+)$")


def tess() -> str:
    found = e05_pdfs.tessdata_dir()
    assert found is not None, "no tessdata folder with fra and eng above tests/"
    return str(found)


@pytest.fixture
def scan_page(monkeypatch, make_page, server):
    monkeypatch.setenv(ocr.ENV, tess())
    return make_page(server)


def open_pdf(page, ui, name, data, pages=1):
    ui.open_bytes(page, name, data)
    ui.wait_open(page, name, pages)
    page.wait_for_function("document.getElementById('page-image').complete")


def page_text(n=0) -> str:
    with document.locked() as doc:
        return doc[n].get_text()


def test_button_disabled_without_document(scan_page, ui):
    button = ui.command(scan_page, "Reconnaissance Textuelle du document (OCR)")
    expect(button).to_be_disabled()
    expect(ui.command(scan_page, "Corriger le scan")).to_be_disabled()


def test_recognise_shows_progress_then_counts_and_refreshes(scan_page, ui):
    page = scan_page
    open_pdf(page, ui, "m.pdf", e05_pdfs.mixed_pdf(), pages=3)
    button = ui.command(page, "Reconnaissance Textuelle du document (OCR)")
    expect(button).to_be_enabled()
    src = page.locator("#page-image").get_attribute("src")

    # hold the answer a moment, to see the state while the OCR runs
    def slow(route):
        time.sleep(0.8)
        route.continue_()

    page.route("**/api/ocr/recognise", slow)
    button.click()
    expect(button).to_be_disabled()
    expect(page.locator(".message.info").last).to_have_text(RUNNING)
    expect(page.locator(".message.success").last).to_have_text(
        "1 page reconnue (1). Pages laissées de côté\u00a0: 2 (aucun texte nouveau), 3 (rien à lire).",
        timeout=30000)
    expect(button).to_be_enabled()
    expect(page.locator(".message.info")).to_have_count(0)
    expect(page.locator("#doc-modified")).to_be_visible()
    expect(page.locator("#page-image")).not_to_have_attribute("src", src)
    assert "Facture" in page_text(0)


def test_nothing_to_recognise_says_so(scan_page, ui):
    page = scan_page
    open_pdf(page, ui, "s.pdf", e05_pdfs.software_pdf())
    ui.command(page, "Reconnaissance Textuelle du document (OCR)").click()
    expect(page.locator(".message.info").last).to_have_text(
        "Aucun texte nouveau trouvé\u00a0: le texte de chaque page est déjà détecté, ou la page est vide.")
    expect(page.locator("#doc-modified")).to_be_hidden()
    expect(page.get_by_role("button", name="Annuler", exact=True)).to_be_disabled()


def test_ctrl_z_and_ctrl_y_after_recognise(scan_page, ui):
    page = scan_page
    open_pdf(page, ui, "g.pdf", e05_pdfs.gray_png_pdf())
    ui.command(page, "Reconnaissance Textuelle du document (OCR)").click()
    expect(page.locator(".message.success").last).to_contain_text("1 page reconnue", timeout=30000)
    undo = page.get_by_role("button", name="Annuler", exact=True)
    expect(undo).to_have_attribute("title", "Annuler\u00a0: reconnaissance du texte (Ctrl+Z)")
    page.locator("#page-image").click(position={"x": 5, "y": 5})  # focus out of any field
    page.keyboard.press("Control+z")
    expect(page.get_by_role("button", name="Rétablir")).to_be_enabled()
    assert page_text(0) == ""
    page.keyboard.press("Control+y")
    expect(page.get_by_role("button", name="Rétablir")).to_be_disabled()
    assert "numéro" in page_text(0)

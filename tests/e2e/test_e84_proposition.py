"""Step 84, points 3 and 4: a PDF without any text proposes its reading at the opening."""

from __future__ import annotations

import pymupdf
import pytest
from playwright.sync_api import expect

from app.engine import ocr
from fixtures import e04_pdfs, e05_pdfs
from fixtures import e41_pdfs as F

CARD = "#e84-proposal"
READ = "Reconnaître le texte"
LATER = "Plus tard"


@pytest.fixture
def quick_ocr(monkeypatch):
    monkeypatch.setenv(ocr.ENV, str(e05_pdfs.tessdata_dir()))
    monkeypatch.setattr(ocr, "_ocr_words", lambda _p, _t: [(pymupdf.Rect(20, 20, 60, 32), "Total")])


def _scan(pages: int = 2) -> bytes:
    return F.scan_pdf(pages, size=(300, 424))


def _open(page, ui, name, data, pages):
    ui.open_bytes(page, name, data)
    ui.wait_open(page, name, pages)


def _asked(page):
    """The answer about the document just opened is known."""
    page.wait_for_function("window.EditorOcrOpening.asked()")


def test_the_proposal_runs_the_reading_then_leaves(quick_ocr, make_page, server, ui):
    page = make_page(server)
    _open(page, ui, "scan.pdf", _scan(), 2)
    card = page.locator(CARD)
    expect(card).to_be_visible()
    expect(card).to_contain_text("Le texte de ce PDF n'est qu'une image")
    # at the top of the page area, and the focus was not taken
    stage, box = page.locator("#stage").bounding_box(), card.bounding_box()
    assert 0 <= box["y"] - stage["y"] <= 60
    # the page is not behind it: its top can be read and clicked
    assert page.locator("#page-image").bounding_box()["y"] >= box["y"] + box["height"]
    assert not page.evaluate("document.getElementById('e84-proposal').contains(document.activeElement)")
    card.get_by_role("button", name=READ, exact=True).click()
    expect(card).to_be_hidden()
    expect(page.locator(".message.success").last).to_have_text("2 pages reconnues (1, 2).", timeout=15000)
    page.wait_for_timeout(800)
    expect(card).to_be_hidden()


def test_later_holds_for_this_opening_only(quick_ocr, make_page, server, ui):
    page = make_page(server)
    page.on("dialog", lambda d: d.accept())
    _open(page, ui, "scan.pdf", _scan(), 2)
    card = page.locator(CARD)
    card.get_by_role("button", name=LATER, exact=True).click()
    expect(card).to_be_hidden()
    # a change of the document, another task: never again in this opening
    page.evaluate("Editor.api('/api/pages/rotate', {json: {pages: [0], delta: 90}}).then(() => Editor.refresh())")
    expect(page.locator("#doc-modified")).to_be_visible()
    ui.open_task(page, "Corriger")
    page.wait_for_timeout(800)
    expect(card).to_be_hidden()
    _open(page, ui, "autre.pdf", _scan(1), 1)
    expect(card).to_be_visible()


def test_no_proposal_for_a_text_a_blank_page_nor_a_part_of_scans(quick_ocr, make_page, server, ui):
    page = make_page(server)
    page.on("dialog", lambda d: d.accept())
    card = page.locator(CARD)
    mixed = pymupdf.open("pdf", _scan(2))
    mixed.new_page().insert_text((72, 72), "Bonjour")
    blank = pymupdf.open()
    blank.new_page()
    for name, data, pages in (("texte.pdf", e04_pdfs.base14_pdf(), None), ("vide.pdf", blank.tobytes(), 1),
                              ("mixte.pdf", mixed.tobytes(), 3)):
        with pymupdf.open("pdf", data) as d:
            pages = d.page_count
        _open(page, ui, name, data, pages)
        _asked(page)
        expect(card).to_be_hidden()
    page.locator("#btn-new").click()
    page.wait_for_timeout(800)
    expect(card).to_be_hidden()


def test_the_proposal_leaves_with_its_document(quick_ocr, make_page, server, ui):
    page = make_page(server)
    page.on("dialog", lambda d: d.accept())
    _open(page, ui, "scan.pdf", _scan(), 2)
    card = page.locator(CARD)
    expect(card).to_be_visible()
    page.locator("#btn-close").click()
    expect(card).to_be_hidden()


def test_no_proposal_without_the_languages(monkeypatch, tmp_path, make_page, server, ui):
    monkeypatch.setenv(ocr.ENV, str(tmp_path))
    page = make_page(server)
    _open(page, ui, "scan.pdf", _scan(), 2)
    _asked(page)
    expect(page.locator(CARD)).to_be_hidden()


def test_the_opening_does_not_wait_for_the_question(quick_ocr, make_page, server, ui):
    page = make_page(server)
    held = []
    page.route("**/api/ocr/opening", lambda route: held.append(route))
    _open(page, ui, "scan.pdf", _scan(), 2)
    expect(page.locator("#page-image")).to_be_visible()
    page.wait_for_timeout(6500)
    # its late answer is no blocked document either
    expect(page.locator("#stuck-banner")).to_be_hidden()
    held[0].continue_()
    expect(page.locator(CARD)).to_be_visible()

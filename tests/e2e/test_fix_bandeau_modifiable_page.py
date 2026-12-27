"""The banner of a scanned PDF offers both gestures, and « Corriger » says that a recognised page
stays an image (2026-12-27): « Reconnaître le texte », the button the banner had, was taken for
« Rendre le texte modifiable »."""

from __future__ import annotations

import pymupdf
import pytest
from playwright.sync_api import expect

from app.engine import document, ocr
from fixtures import e05_pdfs, e35_pdfs
from fixtures import e41_pdfs as F

CARD = "#e84-proposal"
READ = "Identifier le texte"
EDIT = "Indexer tout le contenu"
CLOSE = "Fermer"
CONVERT = "Rendre le texte modifiable"


@pytest.fixture
def quick_ocr(monkeypatch):
    monkeypatch.setenv(ocr.ENV, str(e05_pdfs.tessdata_dir()))
    monkeypatch.setattr(ocr, "_ocr_words", lambda _p, _t: [(pymupdf.Rect(20, 20, 60, 32), "Total")])


def _open(page, ui, data, pages):
    ui.open_bytes(page, "scan.pdf", data)
    ui.wait_open(page, "scan.pdf", pages)
    expect(page.locator(CARD)).to_be_visible()


def _button(page, name):
    return page.locator(CARD).get_by_role("button", name=name, exact=True)


def _convert_in_dialog(page):
    page.locator("#scanedit-dialog").get_by_role("button", name=CONVERT, exact=True).click()


def test_the_banner_converts_the_scan_and_shows_the_way_back(monkeypatch, make_page, server, ui):
    monkeypatch.setenv(ocr.ENV, str(e05_pdfs.tessdata_dir()))
    page = make_page(server)
    _open(page, ui, e35_pdfs.letter(150).data, 1)
    expect(page.locator(CARD).get_by_role("status")).to_have_text("Le PDF est en mode image")
    expect(_button(page, READ).locator("em")).to_have_text("pour rechercher et copier")
    expect(_button(page, EDIT).locator("em")).to_have_text("pour modifier le texte")
    _button(page, EDIT).click()
    # given up in the window: the banner still offers both
    expect(page.locator("#scanedit-dialog")).to_be_visible()
    page.keyboard.press("Escape")
    expect(page.locator("#scanedit-dialog")).to_be_hidden()
    expect(_button(page, READ)).to_be_visible()
    _button(page, EDIT).click()
    _convert_in_dialog(page)
    # « Corriger » opens by itself: the undo card is in view, and nothing is left to convert
    expect(page.locator("#scanedit-after")).to_be_visible(timeout=30000)
    expect(page.locator("#scanedit-lead")).to_be_hidden()
    expect(page.locator(CARD)).to_be_hidden()
    with document.locked() as doc:
        assert "Martin" in doc[0].get_text()


def test_no_conversion_offered_for_letters_drawn_as_shapes(quick_ocr, make_page, server, ui):
    from test_e84_moteur import _outlines, _pdf

    page = make_page(server)
    _open(page, ui, _pdf(_outlines), 1)
    expect(_button(page, READ)).to_be_visible()
    expect(_button(page, EDIT)).to_be_hidden()
    expect(page.locator(CARD).get_by_role("status")).to_have_text("Le PDF est en mode image")


@pytest.mark.parametrize("pages, before, after", [
    (1, "Son texte n'est qu'une image", "Son texte est reconnu, pour le rechercher et le copier, mais la page reste une image"),
    (2, "Leur texte n'est qu'une image", "Leur texte est reconnu, pour le rechercher et le copier, mais les pages restent des images"),
])
def test_corriger_says_that_a_recognised_page_stays_an_image(quick_ocr, make_page, server, ui, pages, before, after):
    page = make_page(server)
    _open(page, ui, F.scan_pdf(pages, size=(300, 424)), pages)
    ui.open_task(page, "Corriger")
    lead = page.locator("#scanedit-lead")
    expect(lead).to_contain_text(before)
    _button(page, READ).click()
    expect(lead).to_contain_text(after, timeout=15000)
    expect(lead.get_by_role("button", name=CONVERT, exact=True)).to_be_enabled()


def test_corriger_says_that_a_part_only_is_recognised(quick_ocr, make_page, server, ui):
    page = make_page(server)
    _open(page, ui, F.scan_pdf(2, size=(300, 424)), 2)
    ui.open_task(page, "Corriger")
    page.evaluate("window.EditorOcr.recognise([0])")
    expect(page.locator("#scanedit-lead")).to_contain_text("Une partie est déjà reconnue", timeout=15000)


@pytest.mark.parametrize("width", [1280, 760, 640])
def test_the_three_buttons_stay_in_the_page_area(quick_ocr, make_page, server, ui, width):
    page = make_page(server)
    page.set_viewport_size({"width": width, "height": 800})
    _open(page, ui, F.scan_pdf(1, size=(300, 424)), 1)
    stage = page.locator("#stage").bounding_box()
    for name in (READ, EDIT, CLOSE):
        box = _button(page, name).bounding_box()
        assert box["x"] >= stage["x"] and box["x"] + box["width"] <= stage["x"] + stage["width"], (name, box, stage)
        assert _button(page, name).evaluate("(b) => b.scrollWidth <= b.clientWidth + 1")
    card = page.locator(CARD).bounding_box()
    cross, first = _button(page, CLOSE).bounding_box(), _button(page, READ).bounding_box()
    if width == 1280:  # one line only
        assert card["height"] <= 72
    else:  # the cross stays at the top, beside the message
        assert cross["y"] + cross["height"] <= first["y"]
        assert card["width"] >= stage["width"] - 30, "the narrow card leaves room unused"
    assert page.locator("#page-image").bounding_box()["y"] >= card["y"] + card["height"]

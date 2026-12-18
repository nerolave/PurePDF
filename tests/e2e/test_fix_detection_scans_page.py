"""The scanned pages are searched for the task « Corriger », never for a PDF only read (2026-12-17)."""

from __future__ import annotations

import os
import re
import time

import pymupdf
import pytest
from playwright.sync_api import expect

from app.engine import scanedit
from fixtures import e05_pdfs
from fixtures.e08_fenetre import real_window

ROUTE = "/api/scanedit/"


def _open(page, ui, name):
    ui.open_bytes(page, name, e05_pdfs.gray_png_pdf())
    ui.wait_open(page, name, 1)
    page.wait_for_function("document.getElementById('page-image').complete")


def test_a_document_read_only_asks_for_no_search_until_corriger(page, ui):
    asked = []
    page.on("request", lambda r: asked.append(r.url) if ROUTE in r.url else None)
    _open(page, ui, "scan.pdf")
    page.wait_for_load_state("networkidle")
    ui.open_task(page, "Ajouter")
    page.wait_for_timeout(500)
    assert asked == []
    ui.open_task(page, "Corriger")
    expect(page.locator("#scanedit-count")).to_have_text("Ce PDF contient 1 page scannée.")
    assert asked


def test_a_document_opened_while_corriger_is_shown_is_searched(page, ui):
    ui.open_bytes(page, "logiciel.pdf", e05_pdfs.software_pdf())
    ui.wait_open(page, "logiciel.pdf", 1)
    ui.open_task(page, "Corriger")
    page.evaluate("window.EditorScanEdit.known()")
    expect(page.locator("#scanedit-lead")).to_be_hidden()
    _open(page, ui, "scan.pdf")
    expect(page.locator("#scanedit-count")).to_have_text("Ce PDF contient 1 page scannée.")


def test_the_panel_of_corriger_opened_again_is_up_to_date(page, ui):
    """Folded, the panel asks for nothing; opened again, it says what the new document holds."""
    ui.open_bytes(page, "logiciel.pdf", e05_pdfs.software_pdf())
    ui.wait_open(page, "logiciel.pdf", 1)
    ui.open_task(page, "Corriger")
    page.evaluate("window.EditorScanEdit.known()")
    page.evaluate("Editor.setPanelOpen(false)")
    asked = []
    page.on("request", lambda r: asked.append(r.url) if ROUTE in r.url else None)
    _open(page, ui, "scan.pdf")
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(500)
    assert asked == []
    page.evaluate("Editor.setPanelOpen(true)")
    expect(page.locator("#scanedit-count")).to_have_text("Ce PDF contient 1 page scannée.")


# ---- the strip, page by page ------------------------------------------------------------------

PAGES = 20


@pytest.fixture
def slow(monkeypatch):
    """Each page takes 0.2 s to read: the pages read, in order."""
    read, real = [], scanedit.is_scanned

    def slowly(page):
        read.append(page.number)
        time.sleep(0.2)
        return real(page)
    monkeypatch.setattr(scanedit, "is_scanned", slowly)
    return read


def _open_long(page, ui):
    """20 scanned pages."""
    out = pymupdf.open()
    for _ in range(PAGES):
        out.insert_pdf(pymupdf.open("pdf", e05_pdfs.gray_png_pdf()))
    ui.open_bytes(page, "long.pdf", out.tobytes())
    ui.wait_open(page, "long.pdf", PAGES)


def test_the_strip_says_the_share_done_while_the_pages_are_read(page, ui, slow):
    _open_long(page, ui)
    strip = page.locator("#scanedit-analysis")
    expect(strip).to_be_hidden()
    ui.open_task(page, "Corriger")
    expect(strip).to_have_text(re.compile(
        r"^Préparation du document pour l'édition\u00a0: \d+\u00a0%, \d+ pages? sur 20, encore \d+ s environ\.$"))
    first = int(strip.get_attribute("aria-valuenow"))
    # the scanned pages found so far are offered at once
    expect(page.locator("#scanedit-count")).to_contain_text("pour l'instant")
    expect(page.locator("#scanedit-convert")).to_be_enabled()
    page.wait_for_function("n => Number(document.getElementById('scanedit-analysis')"
                           ".getAttribute('aria-valuenow')) > n", arg=first)
    expect(page.locator("#scanedit-count")).to_have_text("Ce PDF contient 20 pages scannées.", timeout=15000)
    expect(strip).to_be_hidden()


def test_back_to_reading_hides_the_strip_and_the_search_goes_on(page, ui, slow):
    _open_long(page, ui)
    strip = page.locator("#scanedit-analysis")
    ui.open_task(page, "Corriger")
    expect(strip).to_be_visible()
    ui.open_task(page, "Pages")
    expect(strip).to_be_hidden()
    assert len(slow) < PAGES
    end = time.monotonic() + 15
    while len(slow) < PAGES and time.monotonic() < end:
        page.wait_for_timeout(100)
    assert sorted(slow) == list(range(PAGES))  # every page, each once
    expect(strip).to_be_hidden()
    ui.open_task(page, "Corriger")
    expect(page.locator("#scanedit-count")).to_have_text("Ce PDF contient 20 pages scannées.")
    assert len(slow) == PAGES


def test_a_scan_is_offered_by_a_click_before_the_end_of_the_search(page, ui, slow):
    _open_long(page, ui)
    ui.click_command(page, "Corriger le texte")
    page.locator("#page-image").click(position={"x": 60, "y": 60})
    expect(page.locator("#scanedit-propose")).to_be_visible(timeout=3000)
    assert len(slow) < PAGES


def test_a_short_document_shows_no_strip(page, ui):
    _open(page, ui, "scan.pdf")
    page.evaluate("""() => { window.shown = false; new MutationObserver(() => {
        if (!document.getElementById('scanedit-analysis').hidden) window.shown = true; })
        .observe(document.getElementById('scanedit-analysis'), { attributes: true }); }""")
    ui.open_task(page, "Corriger")
    expect(page.locator("#scanedit-count")).to_have_text("Ce PDF contient 1 page scannée.")
    page.wait_for_timeout(600)
    assert page.evaluate("window.shown") is False


def test_another_document_opened_during_the_search_is_searched_in_its_turn(page, ui, slow):
    """The search of the former document ends, its scanned pages are not told of the new one."""
    _open_long(page, ui)
    strip = page.locator("#scanedit-analysis")
    ui.open_task(page, "Corriger")
    expect(strip).to_be_visible()
    ui.open_bytes(page, "logiciel.pdf", e05_pdfs.software_pdf())
    ui.wait_open(page, "logiciel.pdf", 1)
    expect(strip).to_be_hidden(timeout=3000)
    expect(page.locator("#scanedit-lead")).to_be_hidden()
    read = len(slow)
    page.wait_for_timeout(800)  # four pages of the former document
    assert len(slow) == read < PAGES
    assert page.evaluate("window.EditorScanEdit.known().then((a) => a.pages)") == []


def test_the_strip_fits_a_small_window_above_the_bar_of_the_tool(page, ui, slow):
    page.set_viewport_size({"width": 640, "height": 480})
    _open_long(page, ui)
    ui.click_command(page, "Corriger le texte")
    strip, bar = page.locator("#scanedit-analysis"), page.locator(".ctx:visible")
    expect(strip).to_be_visible()
    expect(bar).to_have_count(1)
    page.wait_for_function("document.getElementById('scanedit-analysis').textContent.includes('%')")
    up, down, stage = strip.bounding_box(), bar.bounding_box(), page.locator("#stage").bounding_box()
    assert down["y"] >= up["y"] + up["height"]
    assert up["x"] >= stage["x"] and up["x"] + up["width"] <= stage["x"] + stage["width"] + 0.5
    assert down["x"] >= stage["x"] and down["x"] + down["width"] <= stage["x"] + stage["width"] + 0.5


@pytest.mark.skipif(os.environ.get("EDITOR_TEST_REAL_WINDOW") != "1",
                    reason="set EDITOR_TEST_REAL_WINDOW=1 to drive the real window")
def test_the_real_window_closes_while_the_pages_are_read(browser, tmp_path, ui):
    """``real_window`` closes it, then checks its exit code and that no process is left."""
    from test_fix_detection_scans import contents_page

    one, long = contents_page(4000), pymupdf.open()
    for _ in range(1500):
        long.insert_pdf(one)
    pdf = tmp_path / "long.pdf"
    long.save(pdf)
    with real_window(pdf, tmp_path, browser.browser_type) as page:
        ui.open_task(page, "Corriger")
        page.wait_for_function("Editor.api('/api/scanedit/analysis').then((a) => a.done > 1)")
        said = page.evaluate("Editor.api('/api/scanedit/analysis')")
        assert said["done"] < said["total"] / 2, said

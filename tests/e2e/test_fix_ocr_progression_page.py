"""Fix ocr-progression (2026-12-18), the page: « Reconnaissance Textuelle du document (OCR) » shows
its share, « Reconnaissance du texte en cours : 33 %, 1 page sur 3 », as the conversion of
« Corriger » does, then its usual result.

The OCR is made up and slowed (one page each 0.7 s), so the share can be seen moving.
"""

from __future__ import annotations

import time

import pymupdf
import pytest
from playwright.sync_api import expect

from app.engine import ocr
from fixtures import e05_pdfs
from fixtures import e41_pdfs as F

R = pymupdf.Rect
WORDS = [(R(20, 20, 60, 32), "Total")]
STEP = 0.7  # s per page read


@pytest.fixture
def slow_ocr(monkeypatch):
    def words(page, _tessdata):
        time.sleep(STEP)
        return list(WORDS)

    # the real languages make the button usable; the reading itself is the made-up one
    monkeypatch.setenv(ocr.ENV, str(e05_pdfs.tessdata_dir()))
    monkeypatch.setattr(ocr, "_ocr_words", words)


def test_the_reading_shows_its_share_then_its_result(slow_ocr, make_page, server, ui):
    page = make_page(server)
    ui.open_bytes(page, "scan.pdf", F.scan_pdf(3, size=(300, 424)))
    ui.wait_open(page, "scan.pdf", 3)
    button = ui.command(page, "Reconnaissance Textuelle du document (OCR)")
    expect(button).to_be_enabled()
    button.click()
    info = page.locator(".message.info")
    expect(info.last).to_have_text("Reconnaissance du texte en cours : 33 %, 1 page sur 3", timeout=10000)
    expect(info.last).to_have_text("Reconnaissance du texte en cours : 66 %, 2 pages sur 3", timeout=10000)
    expect(page.locator(".message.success").last).to_have_text("3 pages reconnues (1, 2, 3).", timeout=20000)
    # the message of the share leaves with the reading, and only one was shown at a time
    expect(info).to_have_count(0)
    expect(button).to_be_enabled()

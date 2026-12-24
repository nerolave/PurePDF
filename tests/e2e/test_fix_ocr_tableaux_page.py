"""Fix « OCR et tableaux » in the page: the button of the recognition, then the icon of the table."""

from __future__ import annotations

import pytest
from playwright.sync_api import expect

from app.engine import ocr
from fixtures import e05_pdfs
from fixtures import e33_pdfs as F33
from fixtures.ocr_tableaux_pdfs import STEPS, outlined


@pytest.fixture
def tessdata(monkeypatch):
    folder = e05_pdfs.tessdata_dir()
    if folder is None:
        pytest.skip("no tessdata folder with fra and eng above tests/")
    monkeypatch.setenv(ocr.ENV, str(folder))


def test_the_table_of_a_recognised_page_is_copied(tessdata, page, server, ui):
    F33.open_pdf(page, server, outlined(), "etapes.pdf", 1)
    ui.command(page, "Reconnaissance Textuelle du document (OCR)").click()
    tag = page.locator('.page-slot[data-page="0"] > .tab-layer .tab-tag')
    expect(tag).to_have_attribute("aria-label", "Tableau", timeout=60000)
    F33.clear_clipboard(page)
    tag.click()
    page.locator("#sel-menu").get_by_role("menuitem", name="Copier le tableau entier", exact=True).click()
    got = F33.read_clipboard(page, "text/plain")["text/plain"]
    assert got == "\n".join("\t".join(row) for row in STEPS)

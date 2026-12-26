"""The guide: « Si un texte ou une image en sort, la fenêtre le signale », a light colour included.
Printers of the test only (tests/fixtures/imprimantes.py), never one of this PC."""

from __future__ import annotations

import pymupdf
import pytest
from playwright.sync_api import expect

from fixtures import e02_pdfs as f
from fixtures import imprimantes as im


@pytest.fixture
def printers(monkeypatch):
    return im.install(monkeypatch)


def pr(page, name):
    return page.locator("#pr-" + name)


def banner(fill) -> bytes:
    """A4, a band of that colour along its top edge."""
    doc = pymupdf.open()
    doc.new_page(width=595, height=842).draw_rect((0, 0, 595, 40), fill=fill, color=None)
    return doc.tobytes()


@pytest.mark.parametrize("fill", [(0, 0, 0.5), (1, 1, 0), (0.8, 0.9, 1)], ids=["dark blue", "yellow", "light blue"])
def test_a_band_cut_by_the_printer_is_said(page, printers, fill):
    f.open_doc(page, banner(fill), name="bandeau.pdf")
    page.keyboard.press("Control+p")
    expect(pr(page, "sheet")).to_be_visible()
    page.locator('input[name="pr-fit"][value="actual"]').check()
    expect(pr(page, "facts")).to_contain_text("100\u00a0%")      # the printer does not reach 12 points of each edge
    expect(pr(page, "warn")).to_be_visible(timeout=1500)

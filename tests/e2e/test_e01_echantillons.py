"""Real PDF of the human (echantillons/, never committed): each one opens and shows its pages."""

from __future__ import annotations

import pymupdf
from playwright.sync_api import expect


def test_samples_open_in_the_page(page, ui):
    for path in ui.sample_pdfs():
        source = pymupdf.open(path)
        if source.needs_pass:
            continue
        count = source.page_count
        page.evaluate("p => Editor._openPath(p)", str(path))
        ui.wait_open(page, path.name, count)
        expect(page.locator(".thumb")).to_have_count(count)

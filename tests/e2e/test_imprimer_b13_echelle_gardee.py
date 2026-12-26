"""Ctrl+P then Enter prints at the size of always, whatever the scale of the printing before.
Printers of the test only (tests/fixtures/imprimantes.py), never one of this PC."""

from __future__ import annotations

import pytest
from playwright.sync_api import expect

from fixtures import e02_pdfs as f
from fixtures import imprimantes as im


@pytest.fixture
def printers(monkeypatch):
    return im.install(monkeypatch)


@pytest.fixture
def ui(page, printers):
    page.evaluate("window.__prints = 0; window.print = () => { window.__prints += 1; }; null")
    f.open_doc(page, f.words_pdf())     # five pages
    return page


def pr(page, name):
    return page.locator("#pr-" + name)


def ask(page):
    page.keyboard.press("Control+p")
    expect(pr(page, "sheet")).to_be_visible()
    expect(pr(page, "ok")).to_be_enabled()


def test_a_scale_does_not_come_back_with_another_document(ui, printers):
    ask(ui)
    pr(ui, "scale").fill("25")
    expect(pr(ui, "facts")).to_contain_text("25\u00a0%")
    ui.keyboard.press("Escape")
    expect(ui.locator("#print-dialog")).to_be_hidden()
    f.open_doc(ui, f.source_pdf(), name="autre.pdf")
    ask(ui)
    expect(ui.locator('input[name="pr-fit"][value="shrink"]')).to_be_checked()
    expect(pr(ui, "facts")).to_contain_text("96\u00a0%")

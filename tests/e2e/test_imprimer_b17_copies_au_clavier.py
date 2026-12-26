"""« Copies assemblées » is the next stop of Tab once several copies are written.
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


def test_tab_reaches_the_collating(ui, printers):
    ask(ui)
    pr(ui, "copies").focus()
    ui.keyboard.press("Control+a")
    ui.keyboard.type("3")
    ui.keyboard.press("Tab")
    expect(pr(ui, "collate")).to_be_enabled()
    expect(pr(ui, "collate")).to_be_focused()

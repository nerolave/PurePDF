"""The copies set in « Propriétés » for one printing are not those of the next one.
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


def test_the_copies_of_the_driver_do_not_come_back(ui, printers):
    printers.dialog = {"copies": 7}
    ask(ui)
    pr(ui, "props").click()
    expect(pr(ui, "copies")).to_have_value("7")
    ui.keyboard.press("Escape")
    expect(ui.locator("#print-dialog")).to_be_hidden()
    ask(ui)
    ui.keyboard.press("Enter")
    expect(ui.locator("#print-dialog")).to_be_hidden()
    assert printers.jobs[-1].want["copies"] == 1, "Ctrl+P then Enter prints seven copies"

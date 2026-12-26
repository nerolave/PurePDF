"""A driver whose window fails says so, and « Imprimer » still works.
Printers of the test only (tests/fixtures/imprimantes.py), never one of this PC."""

from __future__ import annotations

import pytest
from playwright.sync_api import expect

from app import imprimante_windows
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


def test_printing_after_a_failure_of_the_window_of_the_driver(ui, printers, monkeypatch):
    def broken(*args):
        raise imprimante_windows.PrinterError("printer_refused", "DocumentProperties: -1")

    monkeypatch.setattr(imprimante_windows, "properties", broken)
    ask(ui)
    pr(ui, "props").click()
    expect(pr(ui, "error")).to_contain_text("L'imprimante a refusé")
    expect(pr(ui, "props")).to_be_enabled()
    pr(ui, "gray").check()                       # the choices answer again
    expect(pr(ui, "ok")).to_be_enabled(timeout=3000)

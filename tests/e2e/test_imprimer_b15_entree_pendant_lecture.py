"""Ctrl+P then Enter prints, even when Enter comes before the printer has answered.
Printers of the test only (tests/fixtures/imprimantes.py), never one of this PC."""

from __future__ import annotations

import time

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


def test_enter_during_the_reading_of_the_printer_is_not_lost(ui, printers, monkeypatch):
    real = printers.describe
    monkeypatch.setattr(imprimante_windows, "describe", lambda name, mode=None: (time.sleep(0.6), real(name, mode))[1])
    ui.keyboard.press("Control+p")
    expect(pr(ui, "state")).to_contain_text("Lecture de l'imprimante")
    expect(pr(ui, "ok")).to_be_disabled()
    ui.keyboard.press("Enter")
    ui.wait_for_timeout(3000)
    assert len(printers.jobs) == 1, "Enter did nothing, and nothing says so"

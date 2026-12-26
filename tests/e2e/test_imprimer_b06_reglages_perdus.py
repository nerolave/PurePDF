"""What is chosen in the window is not undone by the reading of the printer that ends after it.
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


def test_the_copies_written_while_the_printer_is_read_stay(ui, printers, monkeypatch):
    real = printers.describe
    monkeypatch.setattr(imprimante_windows, "describe", lambda name, mode=None: (time.sleep(1.5), real(name, mode))[1])
    ui.keyboard.press("Control+p")
    expect(pr(ui, "state")).to_contain_text("Lecture de l'imprimante")
    pr(ui, "copies").fill("3")
    pr(ui, "gray").check()
    expect(pr(ui, "copies")).to_have_value("3")
    expect(pr(ui, "ok")).to_be_disabled()              # precondition: written during the reading
    expect(pr(ui, "ok")).to_be_enabled(timeout=8000)
    pr(ui, "ok").click()
    expect(ui.locator("#print-dialog")).to_be_hidden()
    want = printers.jobs[-1].want
    assert (want["copies"], want["color"]) == (3, False), "three copies in black and white were asked"


def test_the_copies_stay_when_another_printer_is_chosen(ui, printers):
    ask(ui)
    pr(ui, "copies").fill("3")
    expect(pr(ui, "facts")).to_contain_text("en 3\u00a0copies")
    pr(ui, "printer").select_option(im.SIMPLE)
    expect(pr(ui, "state")).to_contain_text("recto seul")
    expect(pr(ui, "ok")).to_be_enabled()
    pr(ui, "ok").click()
    expect(ui.locator("#print-dialog")).to_be_hidden(timeout=20000)
    assert len(printers.jobs[-1].pages) == 15, "three copies of five pages were asked"

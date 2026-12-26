"""The guide: Ctrl+P then Enter prints on the printer by default.
Printers of the test only (tests/fixtures/imprimantes.py), never one of this PC."""

from __future__ import annotations

from pathlib import Path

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


def test_ctrl_p_then_enter_goes_to_the_printer_by_default(ui, printers):
    guide = (Path(__file__).resolve().parents[2] / "docs" / "guide.md").read_text(encoding="utf-8")
    if "Ctrl+P puis Entrée imprime tout le document sur l'imprimante par défaut" not in guide:
        pytest.skip("the guide does not say it any more")
    ask(ui)
    expect(pr(ui, "printer")).to_have_value(im.LASER)      # the one by default
    pr(ui, "printer").select_option(im.SIMPLE)
    expect(pr(ui, "state")).to_contain_text("recto seul")
    ui.keyboard.press("Escape")
    expect(ui.locator("#print-dialog")).to_be_hidden()
    ask(ui)
    ui.keyboard.press("Enter")
    expect(ui.locator("#print-dialog")).to_be_hidden()
    assert printers.jobs[-1].name == im.LASER

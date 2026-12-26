"""The tray sent is the one of the settings of the printer, when its list does not name it.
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


@pytest.mark.parametrize("tray", [15, None])     # 15: « source of the form » of Windows; None: not set
def test_the_first_tray_is_not_chosen_for_the_user(ui, printers, monkeypatch, tray):
    real = printers.describe

    def describe(name, mode=None):
        got = real(name, mode)
        got["bins"] = [{"id": 4, "name": "Alimentation manuelle"}, {"id": 1, "name": "Bac 1"}]
        got["now"]["bin"] = tray
        return got

    monkeypatch.setattr(imprimante_windows, "describe", describe)
    ask(ui)
    ui.keyboard.press("Enter")                   # nothing touched
    expect(ui.locator("#print-dialog")).to_be_hidden()
    assert printers.jobs[-1].want["bin"] in (tray, None), "the printing waits for sheets put by hand"

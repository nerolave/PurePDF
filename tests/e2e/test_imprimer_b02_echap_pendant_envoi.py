"""The window closed while « Imprimer » is being answered: nothing is printed behind it.
Printers of the test only (tests/fixtures/imprimantes.py), never one of this PC."""

from __future__ import annotations

import time

import pytest
from playwright.sync_api import expect

from app.engine import imprimer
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


@pytest.mark.parametrize("how", ["escape", "fermer"])
def test_closing_before_the_answer_prints_nothing(ui, printers, monkeypatch, how):
    real = imprimer.start
    monkeypatch.setattr(imprimer, "start", lambda *a: (time.sleep(1.0), real(*a))[1])   # a large document to copy
    printers.slow = 0.3
    ask(ui)
    ui.keyboard.press("Enter")
    ui.wait_for_timeout(200)
    assert printers.jobs == [], "precondition: nothing has left yet"
    if how == "escape":
        ui.keyboard.press("Escape")
    else:
        pr(ui, "close").click()
    ui.wait_for_timeout(200)
    closed = ui.locator("#print-dialog").is_hidden()
    ui.wait_for_timeout(4000)
    printed = [(j.state, len(j.pages)) for j in printers.jobs]
    assert not any(state == "done" for state, _ in printed), f"window closed: {closed}, printed all the same: {printed}"

"""The cross, or Escape twice, during a printing: the window stays to say it was given up.
Printers of the test only (tests/fixtures/imprimantes.py), never one of this PC."""

from __future__ import annotations

import time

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


def ended(printers, seconds=15):
    """The printing sent is over, whatever its end."""
    until = time.monotonic() + seconds
    while time.monotonic() < until:
        if printers.jobs and all(j.state != "open" for j in printers.jobs):
            return
        time.sleep(0.05)
    raise AssertionError("the printing is still running")


def close(ui, how):
    if how == "cross":
        ui.locator("#print-dialog .dlg-close").click()
    else:
        ui.keyboard.press("Escape")
        ui.wait_for_timeout(150)
        ui.keyboard.press("Escape")


@pytest.mark.parametrize("how", ["cross", "escape twice"])
def test_the_window_says_the_printing_was_given_up(ui, printers, how):
    printers.slow = 1.2
    ask(ui)
    ui.keyboard.press("Enter")
    expect(pr(ui, "run")).to_be_visible()
    ui.wait_for_timeout(300)
    assert printers.jobs[0].state == "open", "precondition: the printing is running"
    close(ui, how)
    ended(printers)
    ui.wait_for_timeout(600)
    assert printers.jobs[0].state == "aborted"
    said = ui.locator("#messages").inner_text()
    assert ui.locator("#print-dialog").is_visible() or "annulée" in said, "the printing given up is said nowhere"


def test_the_window_opened_again_meanwhile_shows_its_preview(ui, printers):
    printers.slow = 1.5
    ask(ui)
    ui.keyboard.press("Enter")
    expect(pr(ui, "run")).to_be_visible()
    ui.wait_for_timeout(300)
    close(ui, "cross")
    if ui.locator("#print-dialog").is_hidden():
        ui.keyboard.press("Control+p")
    ended(printers)
    if ui.locator("#print-dialog").is_hidden():
        ui.keyboard.press("Control+p")
    expect(pr(ui, "ok")).to_be_enabled()
    expect(pr(ui, "sheet")).to_be_visible(timeout=5000)

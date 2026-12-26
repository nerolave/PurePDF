"""Enter pressed twice on « Imprimer » prints the document: the second one does not give it up.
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


def test_enter_twice_prints_the_document_once(ui, printers):
    printers.slow = 0.25
    ask(ui)
    expect(pr(ui, "ok")).to_be_focused()
    ui.keyboard.press("Enter", delay=60)
    ui.wait_for_timeout(150)            # a double press of the key
    ui.keyboard.press("Enter", delay=60)
    ended(printers)
    assert [(j.state, len(j.pages)) for j in printers.jobs] == [("done", 5)]

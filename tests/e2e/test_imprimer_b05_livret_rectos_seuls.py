"""A booklet on a printer of both faces, after one that prints one face only was shown.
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


def test_the_faces_forced_by_another_printer_are_given_back(ui, printers):
    ask(ui)
    pr(ui, "printer").select_option(im.SIMPLE)
    expect(pr(ui, "state")).to_contain_text("recto seul")
    pr(ui, "printer").select_option(im.LASER)
    expect(pr(ui, "state")).to_contain_text("recto verso")
    ui.get_by_role("button", name="Livret").click()        # its faces were never touched
    expect(pr(ui, "where")).to_contain_text("Feuille 1 sur 2")
    pr(ui, "ok").click()
    expect(ui.locator("#print-dialog")).to_be_hidden()
    job = printers.jobs[-1]
    assert job.state == "done"
    assert (len(job.pages), job.want["duplex"]) == (4, "short"), "the back of every sheet is missing"

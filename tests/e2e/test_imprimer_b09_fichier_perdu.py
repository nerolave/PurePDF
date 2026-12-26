"""A printing to a file that fails leaves the file that was there.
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


@pytest.mark.parametrize("why", ["printer_refused", "print_given_up"])
def test_the_file_to_replace_survives_a_printing_that_fails(ui, printers, tmp_path, why):
    target = tmp_path / "contrat.pdf"
    target.write_bytes(b"%PDF-1.7 the only copy of a contract")
    ask(ui)
    pr(ui, "printer").select_option(im.FILE)
    expect(pr(ui, "state")).to_contain_text("écrit un fichier .pdf")
    expect(pr(ui, "ok")).to_be_enabled()
    printers.refuse = why
    pr(ui, "ok").click()
    ui.once("dialog", lambda d: d.accept())      # « existe déjà. Le remplacer ? »
    ui.locator("#save-dialog input[type=text]").fill(str(target))
    ui.keyboard.press("Enter")
    expect(pr(ui, "error")).to_be_visible()
    assert printers.jobs == [], "precondition: the printer wrote nothing"
    ui.wait_for_timeout(300)
    assert target.exists(), "the file was deleted, and nothing was written in its place"
    assert target.read_bytes() == b"%PDF-1.7 the only copy of a contract"

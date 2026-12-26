"""The sheets of a poster are joined side by side: they are printed on one face.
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


def test_a_poster_is_never_printed_on_both_faces(ui, printers):
    printers.now["duplex"] = "long"              # the setting of many printers in Windows
    ask(ui)
    expect(pr(ui, "duplex")).to_have_value("long")
    ui.get_by_role("button", name="Affiche", exact=True).click()
    ui.locator("#pr-scope").get_by_label("Plage de pages").fill("1")
    expect(pr(ui, "facts")).to_contain_text("pour 1\u00a0page")
    pr(ui, "ok").click()
    expect(ui.locator("#print-dialog")).to_be_hidden(timeout=15000)
    job = printers.jobs[-1]
    assert len(job.pages) > 1, "precondition: several sheets for the page"
    assert job.want["duplex"] == "off", "half of the pieces of the poster are at the back of the others"

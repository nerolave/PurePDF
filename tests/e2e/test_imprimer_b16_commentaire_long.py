"""The sheet of the comments gives the whole text of each one, a long address included.
Printers of the test only (tests/fixtures/imprimantes.py), never one of this PC."""

from __future__ import annotations

import pytest
from playwright.sync_api import expect

import pymupdf

from app.engine import annoter, imprimer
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


def test_a_long_address_is_printed_whole(ui, printers):
    address = "https://exemple.fr/suivi?jeton=" + "0123456789" * 12 + "FIN"
    annoter.comment("Voir " + address, point={"page": 0, "x": 100, "y": 200})
    ui.evaluate("Editor.refresh().then(() => null)")
    ask(ui)
    pr(ui, "comments").select_option("numbered")
    expect(pr(ui, "where")).to_contain_text("sur 6")
    with pymupdf.open("pdf", imprimer._notes_kept["notes"]["list"]) as sheets:
        width = sheets[0].rect.width
        said = "".join(w[4] for w in sheets[0].get_text("words", clip=pymupdf.INFINITE_RECT()) if w[0] < width)
    assert "Voirhttps://exemple.fr/suivi" in said, "precondition: the comment is on the sheet"
    assert address in said, "the end of the address is cut at the edge of the sheet"

"""Step 91 in the page: the table of a scan gets its icon and goes to the clipboard, what could not be
read is said, a long reading says its page and stops."""

from __future__ import annotations

import time

import pytest
from playwright.sync_api import expect

from app.engine import ocr, selection, tableaux
from fixtures import e05_pdfs, e91_pdfs
from fixtures import e33_pdfs as F33
from fixtures import e74_pdfs as F

COPY = "Copier le tableau entier"


@pytest.fixture
def tessdata(monkeypatch):
    folder = e05_pdfs.tessdata_dir()
    if folder is None:
        pytest.skip("no tessdata folder with fra and eng above tests/")
    monkeypatch.setenv(ocr.ENV, str(folder))


def _tag(page, label="Tableau"):
    tag = page.locator('.page-slot[data-page="0"] > .tab-layer .tab-tag')
    expect(tag).to_have_attribute("aria-label", label, timeout=60000)
    return tag


def _choose(page, tag, entry):
    tag.click()
    page.locator("#sel-menu").get_by_role("menuitem", name=entry, exact=True).click()


def test_the_table_of_a_scan_upside_down_is_copied(page, server, tessdata):
    F33.open_pdf(page, server, e91_pdfs.scan(e91_pdfs.picture(e91_pdfs.draw), 180), "releve.pdf", 1)
    F33.clear_clipboard(page)
    _choose(page, _tag(page), COPY)
    got = F33.read_clipboard(page, "text/plain")["text/plain"].replace("\xa0", " ")
    assert got == "\n".join("\t".join(r) for r in [e91_pdfs.HEAD, *e91_pdfs.ROWS])
    expect(page.get_by_text("Tableau copié.").first).to_be_visible()


def test_a_table_written_by_hand_says_it_is_empty(page, server, tessdata):
    F33.open_pdf(page, server, e91_pdfs.scan(e91_pdfs.picture(e91_pdfs.hand)), "releve.pdf", 1)
    tag = _tag(page)
    _choose(page, tag, COPY)
    expect(page.get_by_text("l'écriture à la main ne peut pas être lue").first).to_be_visible()
    with page.expect_download():
        _choose(page, tag, "Enregistrer en CSV…")
    expect(page.get_by_text("Dans le tableau enregistré, ses cases sont vides").first).to_be_visible()


@pytest.mark.parametrize("entry", [COPY, "Enregistrer pour Excel…"])
def test_a_long_reading_says_its_page_and_stops(page, server, monkeypatch, entry):
    F33.open_pdf(page, server, F.long_table(3), "stock.pdf", 3)
    tag = _tag(page, "Tableau, 3 pages")
    real = tableaux.whole

    def slow(page_no, index, revision=None):
        tableaux._at_page(1)
        for _ in range(400):  # what a scan does: its child is waited for, a step at a time
            selection.step_of_this_thread()()
            time.sleep(0.05)
        return real(page_no, index, revision)

    monkeypatch.setattr(tableaux, "whole", slow)
    _choose(page, tag, entry)
    note = page.locator(".tab-note")
    expect(note).to_contain_text("Lecture du tableau entier\xa0: page 2…", timeout=5000)
    note.get_by_role("button", name="Arrêter").click()
    expect(note).to_be_hidden(timeout=3000)
    expect(page.get_by_text("Lecture du tableau arrêtée.").first).to_be_visible()
    expect(page.locator(".toast-error, .toast.error")).to_have_count(0)
    assert "n'a pas pu" not in page.locator("#toast-slot").inner_text()
    assert "échoué" not in page.locator("#toast-slot").inner_text()

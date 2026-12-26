"""« Fenêtre de Windows » receives the pages chosen, the odd ones only when asked.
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


def test_the_odd_pages_alone_go_to_the_window_of_windows(ui, printers):
    ui.evaluate("""window.print = () => {
      window.__prints += 1;
      window.__pages = [...document.querySelectorAll('#print-view .print-page')].map((i) => Number(i.dataset.page));
    }; null""")
    ask(ui)
    pr(ui, "subset").select_option("odd")
    expect(pr(ui, "where")).to_contain_text("Feuille 1 sur 3")     # pages 1, 3 and 5
    pr(ui, "system").click()
    ui.wait_for_function("window.__prints === 1")
    assert ui.evaluate("window.__pages") == [0, 2, 4]

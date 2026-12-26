"""The button double clicked, or Ctrl+P pressed twice, opens one window « Imprimer », once.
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
    f.open_doc(page, f.words_pdf())     # five pages
    return page


def pr(page, name):
    return page.locator("#pr-" + name)


@pytest.mark.parametrize("how", ["double click", "Ctrl+P twice"])
def test_two_gestures_open_the_window_once(ui, printers, how):
    if how == "double click":
        ui.locator("#btn-print").dblclick()
    else:
        ui.keyboard.press("Control+p")
        ui.keyboard.press("Control+p")
    expect(pr(ui, "sheet")).to_be_visible()
    expect(pr(ui, "ok")).to_be_enabled()
    ui.keyboard.press("Enter")
    f.wait_message(ui, "success", "Document envoyé à l'imprimante")
    assert len(printers.jobs) == 1 and printers.jobs[0].state == "done"
    ui.wait_for_timeout(1500)
    assert ui.locator("#print-dialog").is_hidden(), "the window opens again by itself after the printing"

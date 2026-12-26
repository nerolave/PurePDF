"""A refusal stays written in the window, even when the preview asked before it comes after it.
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
    f.open_doc(page, f.words_pdf())
    return page


def pr(page, name):
    return page.locator("#pr-" + name)


def test_a_late_preview_does_not_wipe_the_refusal(ui, printers, monkeypatch):
    ui.keyboard.press("Control+p")
    expect(pr(ui, "sheet")).to_be_visible()
    expect(pr(ui, "ok")).to_be_enabled()
    real = imprimer.preview
    monkeypatch.setattr(imprimer, "preview", lambda *a: (time.sleep(1.2), real(*a))[1])   # a heavy scan to draw
    printers.refuse = "printer_refused"
    pr(ui, "gray").check()                      # a choice changed just before « Imprimer »
    pr(ui, "ok").click()
    expect(pr(ui, "error")).to_contain_text("L'imprimante a refusé l'impression")
    ui.wait_for_timeout(2500)                   # nobody touches anything
    expect(pr(ui, "error")).to_contain_text("L'imprimante a refusé l'impression", timeout=500)

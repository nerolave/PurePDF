"""Step 84, B01 (review): the banner of a blocked document stayed hidden while the reading answered.

The share of the reading is told without the document lock, so it goes on when the document itself
is stuck. Only the call of the reading may wait behind it: any other late call shows the banner.
"""

from __future__ import annotations

import threading

from playwright.sync_api import expect

from app.engine import document
from test_e84_avancement import BANNER, RECOGNISE, STRIP, _open, slow_ocr  # noqa: F401


def test_a_document_stuck_during_the_reading_still_shows_the_banner(slow_ocr, make_page, server, ui):  # noqa: F811
    page = make_page(server)
    _open(page, ui, 3)
    ui.command(page, RECOGNISE).click()
    expect(page.locator(STRIP)).to_be_visible()
    held, go = threading.Event(), threading.Event()

    def hold():
        with document._lock:
            held.set()
            go.wait(30)

    thread = threading.Thread(target=hold)
    thread.start()
    try:
        assert held.wait(5), "precondition: the lock was not taken"
        page.evaluate("void Editor.refresh()")
        expect(page.locator(BANNER)).to_be_visible(timeout=8000)
    finally:
        go.set()
        thread.join()
    expect(page.locator(BANNER)).to_be_hidden(timeout=5000)
    expect(page.locator(".message.success").last).to_have_text("3 pages reconnues (1, 2, 3).", timeout=40000)

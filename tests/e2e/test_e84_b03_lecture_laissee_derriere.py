"""Step 84, B03 (review): a reading left behind by the opening of another PDF was not followed any
more, and its call, waiting for the page being read, showed the banner over the new document.
"""

from __future__ import annotations

import test_e84_avancement as base
from playwright.sync_api import expect
from test_e84_avancement import BANNER, RECOGNISE, STRIP, _open, slow_ocr  # noqa: F401


def test_the_new_document_never_seems_blocked(monkeypatch, slow_ocr, make_page, server, ui):  # noqa: F811
    monkeypatch.setattr(base, "STEP", 12)
    page = make_page(server)
    page.on("dialog", lambda d: d.accept())
    _open(page, ui, 2)
    ui.command(page, RECOGNISE).click()
    expect(page.locator(STRIP)).to_be_visible()
    page.wait_for_timeout(1000)
    _open(page, ui, 1, "autre.pdf")
    for _ in range(45):  # 9 s, the old page still being read
        assert page.locator(BANNER).is_hidden(), "the banner showed over the new document"
        assert page.locator(STRIP).is_hidden()
        page.wait_for_timeout(200)

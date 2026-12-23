"""Step 84, B02 (validation): a reading asked on a document opened during the reading of the one
before waits for the page still being read, and the strip showed the share of the old reading.
"""

from __future__ import annotations

from playwright.sync_api import expect

from test_e84_avancement import RECOGNISE, STRIP, WATCH, _open, _share, slow_ocr  # noqa: F401


def test_the_strip_never_shows_the_share_of_the_reading_before(slow_ocr, make_page, server, ui):  # noqa: F811
    page = make_page(server)
    page.on("dialog", lambda d: d.accept())
    _open(page, ui, 4)
    ui.command(page, RECOGNISE).click()
    expect(page.locator(STRIP)).to_have_text(_share(1, 4), timeout=12000)
    _open(page, ui, 1, "autre.pdf")
    page.evaluate(WATCH)
    ui.command(page, RECOGNISE).click()
    expect(page.locator(".message.success").last).to_have_text("1 page reconnue (1).", timeout=30000)
    seen = page.evaluate("window.__e84")
    assert seen["texts"][0] == _share(0, 1) and all("sur 4" not in t for t in seen["texts"]), seen["texts"]
    assert seen["banner"] == 0

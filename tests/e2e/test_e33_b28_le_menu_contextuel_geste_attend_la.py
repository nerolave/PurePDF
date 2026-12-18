"""Step 33, B28 (review of B26 and B27): the menu of the right click never waits behind a reading.

The fix of B27 put the calls of the selection asked without a gesture in two lanes, one call at
a time, the tables behind the OCR of the scans. The menu of the right click asks the layer and
the tables of its page too, and it went through the same lanes: while the OCR read a page (up to
120 s in the server), the menu did not open, and no banner said why, the call being one in the
background. A gesture asks by itself, at once, watched by the banner of step 31. Here the reading
of the scan is made 9 s long and the menu is asked 1 s into it.
"""

from __future__ import annotations

import time

import pytest
from playwright.sync_api import expect

from fixtures import e05_pdfs
from fixtures import e33_pdfs as F

SLOW_S = 9


def test_the_menu_of_the_right_click_opens_during_a_long_reading(make_page, server, monkeypatch):
    from app.engine import ocr, selection

    folder = e05_pdfs.tessdata_dir()
    if folder is None:
        pytest.skip("no tessdata folder with fra and eng above tests/")
    monkeypatch.setenv(ocr.ENV, str(folder))
    real = selection._read_apart

    def slow(*args):
        time.sleep(SLOW_S)
        return real(*args)

    monkeypatch.setattr(selection, "_read_apart", slow)
    page = make_page(server)
    # the first call of the tables of the page fails, so that its tables are still unknown when
    # the menu is asked during the reading: asked before the reading, the background asks them
    # again after it; asked after, they wait behind it (and the call of the menu, the first to
    # leave, is the one refused: the menu opens without a table)
    refused = []

    def refuse_first(route):
        if not refused:
            refused.append(route.request.url)
            route.abort()
        else:
            route.continue_()

    page.route("**/api/selection/tables/**", refuse_first)
    with page.expect_file_chooser() as chooser:
        page.get_by_role("button", name="Ouvrir", exact=True).click()
    chooser.value.set_files(files=[{"name": "scan.pdf", "mimeType": "application/pdf", "buffer": F.scan_pdf(1)}])
    expect(page.locator("#doc-name")).to_have_text("scan.pdf")
    note = page.locator("#sel-reading")
    expect(note).to_be_visible(timeout=20000)
    page.wait_for_timeout(1000)
    if not note.is_visible():
        raise RuntimeError("precondition: the reading of the scan runs when the menu is asked")
    box = page.locator('.page-slot[data-page="0"]').bounding_box()
    zoom = page.evaluate("Editor.state.zoom")
    asked = time.monotonic()
    page.mouse.click(box["x"] + 300 * zoom, box["y"] + 120 * zoom, button="right")
    expect(F.menu(page)).to_be_visible(timeout=(SLOW_S - 2) * 1000)
    waited = time.monotonic() - asked
    still = note.is_visible()
    if not still:
        raise RuntimeError(f"precondition: the reading ended before the menu opened ({waited:.1f} s)")
    # 5 s: margin for a loaded machine; behind the reading the menu waits past SLOW_S - 2
    assert waited < 5, f"the menu of the right click opened {waited:.1f} s after the click, behind the reading"

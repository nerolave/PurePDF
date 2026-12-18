"""Step 33, B29 (review of B28): a copy over a table not read yet gets its table without waiting
behind a reading.

Ctrl+C over cells whose tables are not known yet copies the text at once, then asks the tables of
those pages and copies again with the table (text/html). The fix of B28 gave tablesOf a second
argument, « gesture », and the listener of the copy called ``pagesWithout.map(tablesOf)``: the
index of map became that argument, so the first page went to the lane of the background, behind
the OCR of a scan (up to 120 s), and the table came that late, over whatever the user had copied
since. Here a page of a table is followed by a scan whose reading is made 12 s long; the tables
are refused until that reading runs, so that they are still unknown at the copy.
"""

from __future__ import annotations

import re
import time

import pymupdf
import pytest
from playwright.sync_api import expect

from fixtures import e05_pdfs
from fixtures import e33_pdfs as F

SLOW_S = 12


def _table_then_scan() -> bytes:
    out = pymupdf.open("pdf", F.table_pdf("lined"))
    out.insert_pdf(pymupdf.open("pdf", F.scan_pdf(1)))
    return out.tobytes()


def _rows(html: str) -> list[list[str]]:
    return [[re.sub(r"<[^>]+>", "", c).strip() for c in re.findall(r"<td[^>]*>(.*?)</td>", row, re.S)]
            for row in re.findall(r"<tr>(.*?)</tr>", html, re.S)]


def test_a_copy_over_cells_gets_its_table_during_a_long_reading(make_page, server, monkeypatch):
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
    page.set_viewport_size({"width": 1280, "height": 2800})  # both pages shown at once
    allow = []
    page.route("**/api/selection/tables/**", lambda route: route.continue_() if allow else route.abort())
    F.grant_clipboard(page, server)
    with page.expect_file_chooser() as chooser:
        page.get_by_role("button", name="Ouvrir", exact=True).click()
    chooser.value.set_files(files=[{"name": "mixte.pdf", "mimeType": "application/pdf", "buffer": _table_then_scan()}])
    expect(page.locator("#doc-name")).to_have_text("mixte.pdf")
    note = page.locator("#sel-reading")
    expect(note).to_be_visible(timeout=20000)
    allow.append(True)  # the reading runs: the tables are not known, the copy asks them
    words = F.words(page, 0)
    expect(words.filter(has_text="Nom").first).to_be_visible()
    F.clear_clipboard(page)
    F.drag_select(page, words.filter(has_text="Nom").first, words.filter(has_text="Lyon").first)
    copied = time.monotonic()
    page.keyboard.press("Control+c")
    try:
        # 6 s: margin for a loaded machine; behind the reading the table comes only after SLOW_S
        got = F.read_clipboard(page, "text/html", timeout=6)
    except AssertionError:
        got = None
    waited = time.monotonic() - copied
    if not note.is_visible():
        raise RuntimeError(f"precondition: the reading ended before the table came ({waited:.1f} s)")
    assert got is not None, "the table of the copy did not come within 6 s: it waits behind the reading"
    assert _rows(got["text/html"]) == F.LINED

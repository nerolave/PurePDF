"""Step 38, ergonomics pass: on the tab « Pages » of the navigation pane, the tab « Signets » runs
into the count of pages (#thumbs-count) of the header.

Recipe point 6: the column of the thumbnails becomes a pane with two tabs « Pages » and
« Signets », readable and recognisable. At a window of 1024 x 720 (the column is 124 px wide,
app.css), or at 1280 x 900 once the pane is narrowed by its grip, the label « Signets » and the
count of pages are drawn over each other (« SIGNET6 »): neither reads. Expected: the label of
each tab and the count each keep their own room, inside the pane.
"""

from __future__ import annotations

import pytest
from playwright.sync_api import expect

from fixtures import e38_pdfs

BOXES = """() => {
  const box = (el) => { const r = document.createRange(); r.selectNodeContents(el); const b = r.getBoundingClientRect();
                        return {left: b.left, right: b.right, top: b.top, bottom: b.bottom}; };
  const nav = document.querySelector('nav.thumbs').getBoundingClientRect();
  return {pane: {left: nav.left, right: nav.right}, pages: box(document.getElementById('e38-tab-pages')),
          signets: box(document.getElementById('e38-tab-signets')), count: box(document.getElementById('thumbs-count')),
          countText: document.getElementById('thumbs-count').textContent};
}"""


def open_on_pages(page, ui, tmp_path):
    path = e38_pdfs.liens_pdf(tmp_path)
    page.evaluate("p => Editor._openPath(p)", str(path))
    ui.wait_open(page, "liens.pdf", e38_pdfs.PAGES)
    pages_tab = page.get_by_role("tablist", name="Volet de navigation").get_by_role("tab", name="Pages", exact=True)
    pages_tab.click()
    expect(pages_tab).to_have_attribute("aria-selected", "true")
    expect(page.locator("#thumbs-count")).to_be_visible()


def _meet(a, c) -> bool:
    return a["left"] < c["right"] and c["left"] < a["right"] and a["top"] < c["bottom"] and c["top"] < a["bottom"]


def assert_apart(b):
    # precondition, read apart: the count says the 6 pages of the document
    assert b["countText"].strip() == str(e38_pdfs.PAGES), b
    # the defect: « Signets » runs into the count (on one line or two, each keeps its own room)
    assert not _meet(b["signets"], b["count"]) and not _meet(b["pages"], b["count"]), (
        f"« Signets » ends at x={b['signets']['right']:.1f}, the count starts at x={b['count']['left']:.1f}, "
        f"on the same line: they overlap ({b})")
    for key in ("pages", "signets", "count"):
        assert b["pane"]["left"] <= b[key]["left"] and b[key]["right"] <= b["pane"]["right"], (key, b)


def test_signets_and_the_count_overlap_at_1024(page, ui, tmp_path):
    page.set_viewport_size({"width": 1024, "height": 720})
    open_on_pages(page, ui, tmp_path)
    b = page.evaluate(BOXES)
    assert b["pane"]["right"] - b["pane"]["left"] == pytest.approx(124, abs=2), b
    assert_apart(b)


def test_signets_and_the_count_overlap_once_the_pane_is_narrowed(page, ui, tmp_path):
    open_on_pages(page, ui, tmp_path)
    grip = page.get_by_role("separator", name="Largeur du volet de navigation")
    grip.focus()
    page.keyboard.press("Home")  # the narrowest width the grip allows
    page.wait_for_timeout(200)
    b = page.evaluate(BOXES)
    assert b["pane"]["right"] - b["pane"]["left"] == pytest.approx(120, abs=2), b
    assert_apart(b)

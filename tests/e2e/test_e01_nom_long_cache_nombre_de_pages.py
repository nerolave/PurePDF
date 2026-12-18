"""Defect (t3 ergonomics): at 1024 x 700, a long file name pushes the number of pages (and the
"modifié" mark) out of the window.

Recipe 6: the document shows with its name and its number of pages; recipe 16: the "modifié"
mark stays visible. A name of 140 characters without spaces (underscores, as many downloaded
statements and invoices are named) made the title wider than the window: the page scrolled
horizontally, "1 page" and "modifié" lay beyond the right edge, and the message "Document
ouvert : ..." overflowed its frame.

Expected: the number of pages and the "modifié" mark stay inside the window, the page does not
scroll horizontally, and the message keeps its text inside its frame, whatever the length of
the name (ellipsis, wrap, or any other layout).

Changed at step 23: since step 09 (73cced3, Atelier base) the toolbar hides its count under
1280 pixels and the count of the pages shows in the head of the thumbnail column instead; the
step 01 version of this test required the hidden #doc-pages and failed on that, not on the
defect. The count is now read wherever it is shown.
"""

from __future__ import annotations

from playwright.sync_api import expect

from fixtures import e01_pdfs

NAME = ("Releve_de_compte_courant_" + "x" * 115)[:140] + ".pdf"


def _inside(page, locator, what):
    box = locator.bounding_box()
    width = page.evaluate("window.innerWidth")
    if box is None or box["width"] <= 0:
        raise RuntimeError(f"precondition: {what} is not rendered")
    assert box["x"] >= 0 and box["x"] + box["width"] <= width, (
        f"{what} lies outside the window of width {width}: {box}")


def test_page_count_stays_in_window_with_long_name(ext_page, ui):
    page = ext_page
    page.set_viewport_size({"width": 1024, "height": 700})
    ui.open_bytes(page, NAME, e01_pdfs.simple_pdf())
    ui.wait_open(page, NAME, 1)
    page.get_by_role("button", name="Tamponner").click()
    expect(page.locator("#doc-modified")).to_be_visible()

    shown = [c for c in ("#doc-pages", "#thumbs-count") if page.locator(c).is_visible()]
    if not shown:
        raise RuntimeError("precondition: no count of the pages is shown")
    for count in shown:
        _inside(page, page.locator(count), f"the count of the pages {count}")
    _inside(page, page.locator("#doc-modified"), "the mark 'modifié'")

    overflow = page.evaluate("""() => [document.documentElement.scrollWidth - innerWidth,
                                       document.body.scrollWidth - innerWidth]""")
    assert max(overflow) <= 0, f"the page scrolls horizontally by {overflow} pixels"

    opened = page.locator(".message", has_text="Document ouvert").last
    expect(opened).to_be_visible()
    sizes = opened.evaluate("""m => {
        const r = m.getBoundingClientRect();
        return {scroll: m.scrollWidth, client: m.clientWidth, right: r.right, width: innerWidth}; }""")
    assert sizes["scroll"] <= sizes["client"] and sizes["right"] <= sizes["width"], (
        f"the message 'Document ouvert' overflows its frame: {sizes}")

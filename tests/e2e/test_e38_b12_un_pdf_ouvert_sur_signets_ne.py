"""Step 38, B12: a PDF opened on « Signets » never prepares its thumbnails.

core.js gives the thumbnails their address (lazy images) once the current page is shown, or after
3 s. A PDF with bookmarks opens its pane on « Signets », and the list of the thumbnails was hidden
by display:none: a lazy image without a box is never asked. Back on « Pages », the thumbnails were
asked during the navigation, behind every call of the links: on the human's PDF each jump by a
thumbnail took 3 to 4 s instead of 0.8 s, and the test of recipe point 9 fell at page 13.
Expected: the thumbnails near the start of the list load while « Signets » is shown.
"""

from __future__ import annotations

from playwright.sync_api import expect

from fixtures import e38_pdfs

LOADED = "[...document.querySelectorAll('#thumbnails img')].filter(i => i.naturalWidth > 0).length"


def test_the_thumbnails_load_while_the_bookmarks_are_shown(page, ui, tmp_path):
    path = e38_pdfs.liens_pdf(tmp_path)
    page.evaluate("p => Editor._openPath(p)", str(path))
    ui.wait_open(page, "liens.pdf", e38_pdfs.PAGES)
    # step 67: a PDF opens on « Pages », the user chooses « Signets »
    page.get_by_role("tablist", name="Volet de navigation").get_by_role("tab", name="Signets", exact=True).click()
    tabs = page.get_by_role("tablist", name="Volet de navigation")
    marks_tab = tabs.get_by_role("tab", name="Signets", exact=True)
    # precondition, read apart: the pane is on « Signets » and core.js gave the thumbnails their address
    expect(marks_tab).to_have_attribute("aria-selected", "true")
    page.wait_for_function("[...document.querySelectorAll('#thumbnails img')].every(i => i.getAttribute('src'))",
                           timeout=10000)
    expect(page.locator("#thumbnails")).to_be_hidden()
    page.wait_for_function(f"{LOADED} === {e38_pdfs.PAGES}", timeout=10000)
    assert page.evaluate(LOADED) == e38_pdfs.PAGES
    # still on « Signets »: nothing chose « Pages » to load them
    expect(marks_tab).to_have_attribute("aria-selected", "true")


def test_back_on_pages_the_thumbnails_are_shown_and_clickable(page, ui, tmp_path):
    """The other side: hidden with its box kept, the list still comes back whole on « Pages »."""
    path = e38_pdfs.liens_pdf(tmp_path)
    page.evaluate("p => Editor._openPath(p)", str(path))
    ui.wait_open(page, "liens.pdf", e38_pdfs.PAGES)
    # step 67: a PDF opens on « Pages », the user chooses « Signets »
    page.get_by_role("tablist", name="Volet de navigation").get_by_role("tab", name="Signets", exact=True).click()
    tabs = page.get_by_role("tablist", name="Volet de navigation")
    expect(tabs.get_by_role("tab", name="Signets", exact=True)).to_have_attribute("aria-selected", "true")
    # on « Signets », the thumbnails take no click: the tree of the bookmarks is under the mouse
    marks = page.locator("#e38-marks li[role=treeitem]").first
    expect(marks).to_be_visible()
    tabs.get_by_role("tab", name="Pages", exact=True).click()
    nav = page.get_by_role("navigation", name="Vignettes des pages")
    expect(page.locator("#thumbnails")).to_be_visible()
    expect(page.locator("#e38-marks")).to_be_hidden()
    nav.get_by_role("button", name=f"Page {e38_pdfs.PAGES}", exact=True).click()
    page.wait_for_function(f"Editor.state.page === {e38_pdfs.PAGES - 1}")

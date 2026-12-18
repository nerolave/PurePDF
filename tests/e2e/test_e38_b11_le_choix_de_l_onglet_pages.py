"""Step 38, B11: the tab « Pages » chosen by the user is taken back by bookmarks read late.

A PDF with bookmarks opens its pane on « Signets » once its bookmarks are read (autoTab). Since
B10 the links of the pages shown are asked first, so the bookmarks come later behind the calls of
the other steps; on the human's PDF under load, the user (or the test of recipe point 9) clicks
« Pages », then the answer of the bookmarks arrives and switches the pane to « Signets »: the
thumbnails vanish under the mouse.
Expected: once the user chose a tab, the bookmarks read later keep it.
The answer of the bookmarks is held in the page (fetch wrapped) until the tab is chosen, so the
order is set by the test, not by the load of the computer.
"""

from __future__ import annotations

from playwright.sync_api import expect

from fixtures import e38_pdfs

HOLD = """() => {
  window.__held = [];
  const f = window.fetch;
  window.fetch = (u, i) => {
    const p = f(u, i);
    if (!String(u).includes('/api/liens/signets')) return p;
    return new Promise((done) => window.__held.push(() => done(p)));
  };
}"""


def test_the_tab_pages_chosen_stays_when_the_bookmarks_come_later(page, ui, tmp_path):
    path = e38_pdfs.liens_pdf(tmp_path)
    page.evaluate(HOLD)
    page.evaluate("p => Editor._openPath(p)", str(path))
    ui.wait_open(page, "liens.pdf", e38_pdfs.PAGES)
    page.wait_for_function("window.__held.length > 0")
    tabs = page.get_by_role("tablist", name="Volet de navigation")
    pages_tab = tabs.get_by_role("tab", name="Pages", exact=True)
    pages_tab.click()
    expect(pages_tab).to_have_attribute("aria-selected", "true")
    page.evaluate("window.__held.splice(0).forEach((go) => go())")
    # precondition, read apart: the bookmarks arrived and were drawn
    expect(page.locator("#e38-marks li[role=treeitem]").first).to_be_attached()
    expect(pages_tab).to_have_attribute("aria-selected", "true")
    expect(page.get_by_role("navigation", name="Vignettes des pages")
           .get_by_role("button", name="Page 1", exact=True)).to_be_visible()


def test_without_a_choice_the_pane_still_opens_on_the_bookmarks(page, ui, tmp_path):
    """The other side: no tab chosen, the bookmarks read late. Until step 67 they opened « Signets »;
    since, a PDF always opens on « Pages » (decision of the human, 2026-12-10) and they leave it there."""
    path = e38_pdfs.liens_pdf(tmp_path)
    page.evaluate(HOLD)
    page.evaluate("p => Editor._openPath(p)", str(path))
    ui.wait_open(page, "liens.pdf", e38_pdfs.PAGES)
    page.wait_for_function("window.__held.length > 0")
    page.evaluate("window.__held.splice(0).forEach((go) => go())")
    expect(page.locator("#e38-marks li[role=treeitem]").first).to_be_attached()
    pages_tab = page.get_by_role("tablist", name="Volet de navigation").get_by_role("tab", name="Pages", exact=True)
    expect(pages_tab).to_have_attribute("aria-selected", "true")

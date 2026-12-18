"""Step 74, ergonomics: a long save of a whole table is taken for a document that hangs.

« Enregistrer pour Excel… » reads every page of the table, a second a page without lines. The call is
one of the user for the banner of step 31: after 5 s the page says « Le document ne répond plus » and
offers « Fermer de force », while the save goes on well. The copy of the same table, as long, does not.
Expected: no such banner during a normal save. The native dialog is replaced (no window here); the
first call of the save waits 6.5 s, as a long reading does."""

import re

from playwright.sync_api import expect

from fixtures import e33_pdfs as F33
from fixtures import e74_pdfs as F


def test_a_long_save_is_not_said_to_hang(page, server, tmp_path):
    F33.open_pdf(page, server, F.long_table(3), "stock.pdf", 3)
    tag = page.locator('.page-slot[data-page="0"] .tab-tag')
    expect(tag).to_have_text("Tableau, 3 pages", timeout=20000)
    target = tmp_path / "stock.xlsx"
    page.evaluate("(p) => { Editor.native = true; Editor.pickSavePath = async () => p; }", str(target))
    held, calls = [], []

    def hold(route):
        calls.append(route.request.url)
        if len(calls) == 1:
            held.append(route)
        else:
            route.continue_()

    page.route(re.compile(r"/api/(selection/save-table|tableaux/(whole|file)/)"), hold)
    tag.click()
    page.locator("#sel-menu").get_by_role("menuitem", name="Enregistrer pour Excel…").click()
    page.wait_for_timeout(6500)
    assert held, "the save asked nothing to the server"
    said = page.locator("#stuck-banner").inner_text() if page.locator("#stuck-banner").is_visible() else ""
    held[0].continue_()
    expect(page.get_by_text("Tableau enregistré").first).to_be_visible(timeout=20000)
    assert target.is_file()
    assert said == ""

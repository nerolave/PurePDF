"""B03: when the search of the next pages of a table failed once, « Copier le tableau entier »
copied one page and said « Tableau copié. ». It asks the server again, which joins the pages."""

from __future__ import annotations

import json

import pytest
from playwright.sync_api import expect

from fixtures import e33_pdfs as F33
from fixtures import e74_pdfs as F

WHOLE = "\n".join("\t".join(row) for row in F.long_rows(3))


def _failing(page, way: str) -> None:
    def answer(route):
        if way == "500":
            route.fulfill(status=500, body="{}")
            return
        n = int(route.request.url.split("/link/")[1].split("?")[0])
        rev = int(route.request.url.split("rev=")[1])
        route.fulfill(content_type="application/json",
                      body=json.dumps({"revision": rev, "page": n, "next": None, "failed": True}))

    page.route("**/api/tableaux/link/**", answer)


@pytest.mark.parametrize("way", ["failed", "500"])
def test_the_whole_table_is_copied_after_a_failed_search(page, server, way):
    _failing(page, way)
    with page.expect_response("**/api/tableaux/link/**", timeout=20000):
        F33.open_pdf(page, server, F.long_table(3), "stock.pdf", 3)
    page.locator('.page-slot[data-page="0"] .tab-tag').click()
    F33.clear_clipboard(page)
    page.locator("#sel-menu").get_by_text("Copier le tableau entier", exact=True).click()
    expect(page.get_by_text("Tableau copié, 3 pages.").first).to_be_visible(timeout=20000)
    assert F33.read_clipboard(page, "text/plain")["text/plain"] == WHOLE


@pytest.mark.parametrize("way", ["failed", "500"])
def test_a_search_that_failed_is_not_asked_again_without_end(page, server, way):
    asked = []
    page.on("request", lambda r: asked.append(r.url) if "/api/tableaux/link/" in r.url else None)
    _failing(page, way)
    F33.open_pdf(page, server, F.long_table(3), "stock.pdf", 3)
    expect(page.locator('.page-slot[data-page="0"] .tab-tag')).to_be_visible()
    page.wait_for_timeout(3000)
    assert asked and len(asked) == len(set(asked))

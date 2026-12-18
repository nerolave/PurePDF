"""« Sélectionner »: a search of the tables that failed in the server is not kept by the page.

The engine (app/engine/selection.py) answers ``"failed": true`` with an empty list, kept nowhere,
when the search of the tables of a page failed or was too late. The defect: app/static/selection.js
put that empty list in its own map of the revision and never asked again, so the menu of the
right click had no « Copier le tableau » on that page until the document changed.

Expected: a failed reply is not kept; the page does not ask again by itself (each try is a slow
search: no retry loop), and the next gesture that needs the tables, the right click on the page,
asks again and finds the table. The first reply of GET /api/selection/tables/<n> is given by
``page.route``; the next ones are the real ones.
"""

from __future__ import annotations

import json
from urllib.parse import parse_qs, urlparse

from playwright.sync_api import expect

from fixtures import e33_pdfs as F

IN_TABLE = (120, 111)  # a point in the first cell of the table (points of the page)
QUIET_MS = 5500        # longer than the spaced retries of a broken route (1 s then 3 s)


def test_a_failed_search_of_the_tables_is_asked_again_by_the_next_right_click(page, server):
    seen: list[str] = []

    def answer(route):
        seen.append(route.request.url)
        if len(seen) > 1:
            route.continue_()
            return
        rev = int(parse_qs(urlparse(route.request.url).query)["rev"][0])
        route.fulfill(status=200, content_type="application/json", body=json.dumps(
            {"revision": rev, "page": 0, "name": "tableau", "tables": [], "failed": True}))

    page.route("**/api/selection/tables/**", answer)
    F.open_pdf(page, server, F.table_pdf("lined"), "tableau.pdf", 1)
    page.mouse.move(5, 5)
    page.wait_for_timeout(QUIET_MS)
    assert len(seen) == 1, f"the page asked the tables {len(seen)} times by itself after a failed search: {seen}"

    F.right_click(page, 0, *IN_TABLE)
    expect(F.menu(page).get_by_role("menuitem", name="Copier le tableau")).to_be_visible()
    assert len(seen) == 2, f"the right click asked the tables {len(seen) - 1} times, once expected"

    # found: kept now, a second right click asks nothing
    page.keyboard.press("Escape")
    expect(F.menu(page)).to_be_hidden()
    F.right_click(page, 0, *IN_TABLE)
    expect(F.menu(page).get_by_role("menuitem", name="Copier le tableau")).to_be_visible()
    assert len(seen) == 2, f"tables found are asked again: {len(seen)} requests"

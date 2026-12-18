"""Step 33, defect B14: a route of the tables that fails made the page ask it again every 300 ms,
without end.

The defect: in app/static/selection.js, tablesOf put nothing in ``tables`` when
/api/selection/tables/<n> failed (or answered another revision), so tablesSoon saw the page
still without tables and asked it again every 300 ms as long as the revision stayed the same.
The same held for the text layer (/api/selection/page/<n>): a failure made place() ask it again
at the next frame.

Expected: every request the page renews by itself after a failure (layer, tables) is retried a
bounded number of times, spaced; a selection over the cells is then copied as text, without
a table and without an error. The routes fail by ``page.route`` (status 500), the mouse stays
still, and the requests are counted for a few seconds.
"""

from __future__ import annotations

from playwright.sync_api import expect

from fixtures import e33_pdfs as F

# at most the first request and two spaced retries, whatever the time waited
MAX_REQUESTS = 3
WATCH_MS = 5000


def failing(page, pattern: str) -> list[str]:
    """Make every request of ``pattern`` answer 500; the list of the requests seen."""
    seen: list[str] = []

    def answer(route):
        seen.append(route.request.url)
        route.fulfill(status=500, content_type="application/json", body='{"detail": "broken for the test"}')

    page.route(pattern, answer)
    return seen


def test_a_failing_tables_route_is_not_asked_again_without_end(page, server):
    """The tables of a text page cannot be read: the page asks them a bounded number of times,
    then a drag over the cells and Ctrl+C copy the words as text, without a table, no error."""
    seen = failing(page, "**/api/selection/tables/**")
    F.open_pdf(page, server, F.table_pdf("lined"), "tableau.pdf", 1)
    page.mouse.move(5, 5)
    page.wait_for_timeout(WATCH_MS)
    assert seen, "the tables were never asked: the test exercises nothing"
    assert len(seen) <= MAX_REQUESTS, f"{len(seen)} requests of the tables in {WATCH_MS} ms: {seen}"
    settled = len(seen)
    page.wait_for_timeout(2000)
    assert len(seen) == settled, f"the tables are still asked: {len(seen)} requests"

    words = F.words(page)
    F.clear_clipboard(page)
    F.drag_select(page, words.filter(has_text="Nom").first, words.filter(has_text="Lyon").first)
    page.keyboard.press("Control+c")
    got = F.read_clipboard(page, "text/plain")
    assert "Nom" in got["text/plain"] and "Lyon" in got["text/plain"]
    assert "\t" not in got["text/plain"]
    assert "<table" not in got.get("text/html", "")
    expect(page.get_by_text("échoué")).to_have_count(0)


def test_a_failing_layer_route_is_not_asked_again_without_end(page, server):
    """The same category: the text layer of the page cannot be read; it is asked a bounded
    number of times, and the page stays shown and usable."""
    seen = failing(page, "**/api/selection/page/**")
    F.grant_clipboard(page, server)
    with page.expect_file_chooser() as chooser:
        page.get_by_role("button", name="Ouvrir", exact=True).click()
    chooser.value.set_files(files=[{"name": "tableau.pdf", "mimeType": "application/pdf", "buffer": F.table_pdf("lined")}])
    expect(page.locator("#doc-name")).to_have_text("tableau.pdf")
    page.mouse.move(5, 5)
    page.wait_for_timeout(WATCH_MS)
    assert seen, "the layer was never asked: the test exercises nothing"
    assert len(seen) <= MAX_REQUESTS, f"{len(seen)} requests of the layer in {WATCH_MS} ms"
    settled = len(seen)
    page.wait_for_timeout(2000)
    assert len(seen) == settled, f"the layer is still asked: {len(seen)} requests"
    expect(page.locator("#page-image")).to_be_visible()

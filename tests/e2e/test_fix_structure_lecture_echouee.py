"""Review of the page, finding 13: a failed read left « Lecture de la structure… » for ever.

The defect: ``load`` of app/static/structure.js drew a refused or failed GET /api/structure as a
read in progress, and nothing asked again until the revision changed or the task was left and
entered again: the panel looked busy with nothing running.

Expected: the panel says that the structure could not be read, with a button « Réessayer » that
reads again. The route fails by ``page.route`` (status 500), then is let through.
"""

from __future__ import annotations

from playwright.sync_api import expect

from fixtures import e06_pdfs

FAILED = "La structure n'a pas pu être lue."


def test_a_failed_read_is_said_and_can_be_tried_again(page, ui):
    seen: list[str] = []
    broken = [True]

    def answer(route):
        seen.append(route.request.url)
        if broken[0]:
            route.fulfill(status=500, content_type="application/json", body='{"detail": "broken for the test"}')
        else:
            route.continue_()

    page.route("**/api/structure", answer)
    ui.open_bytes(page, "plain.pdf", e06_pdfs.CASES["plain"]())
    ui.wait_open(page, "plain.pdf", 2)
    ui.open_task(page, "Structure")
    panel = page.locator("#panel-structure")
    failure = panel.get_by_text(FAILED)
    expect(failure).to_be_visible()
    assert seen, "the structure was never asked: the test exercises nothing"
    expect(failure).to_have_class("error")
    expect(panel.get_by_text("Lecture de la structure…")).to_have_count(0)
    retry = panel.get_by_role("button", name="Réessayer", exact=True)
    expect(retry).to_be_visible()

    # still failing: the failure is said again, never a read without end
    asked = len(seen)
    with page.expect_response("**/api/structure"):
        retry.click()
    assert len(seen) == asked + 1, f"« Réessayer » asked {len(seen) - asked} reads, one expected"
    expect(panel.get_by_text(FAILED)).to_be_visible()
    expect(panel.get_by_text("Lecture de la structure…")).to_have_count(0)

    broken[0] = False
    panel.get_by_role("button", name="Réessayer", exact=True).click()
    expect(panel.get_by_role("heading", name="Métadonnées")).to_be_visible()
    expect(panel.get_by_role("heading", name="Objets")).to_be_visible()
    expect(panel.get_by_text(FAILED)).to_have_count(0)

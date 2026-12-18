"""Step 59, recette points 9 and 12 in Chromium: two defects of step 58 taken back here.

B03: « Oublier » of the mentions leaves the place « Fait à » kept (the route deletes each mention, never
the place); the question now says so, and the place is indeed still there after the forget.
B04: a button « Oublier » with nothing to forget was drawn as an active one (.btn won over
:where(button):disabled); it now loses its frame and its fill and wears a dashed line, so that it is told
apart otherwise than by its colour.
"""

from __future__ import annotations

from playwright.sync_api import expect

from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401 - autouse: never the real folder of the preferences

CALL = """async ([method, path, body]) => {
  const h = {'X-Editor-Token': new URLSearchParams(location.hash.slice(1)).get('token'), 'Content-Type': 'application/json'};
  const r = await fetch(path, {method, headers: h, body: body ? JSON.stringify(body) : undefined});
  return r.json();
}"""


def view(page):
    return page.locator("#panel-slot")


def open_view(page):
    page.get_by_role("navigation", name="Tâches").get_by_role("button", name="Options", exact=True).click()
    expect(view(page).locator("#e58-forget-mentions-state")).not_to_contain_text("lecture")


def test_b03_the_question_of_forget_the_mentions_says_the_place_stays_and_it_does(page):
    page.evaluate(CALL, ["POST", "/api/mentions", {"text": "Lu et approuvé"}])
    page.evaluate(CALL, ["PUT", "/api/mentions/lieu", {"place": "Lyon"}])
    asked = []
    page.on("dialog", lambda d: (asked.append(d.message), d.accept()))
    open_view(page)
    view(page).get_by_role("button", name="Oublier les mentions").click()
    expect(view(page).locator("#e58-forget-mentions-state")).to_have_text("Aucune mention n'est gardée.")
    assert len(asked) == 1 and "Le lieu « Fait à » reste gardé." in asked[0], asked
    got = page.evaluate(CALL, ["GET", "/api/mentions", None])
    assert got["mentions"] == [] and got["place"] == "Lyon", got


def test_b04_a_disabled_forget_is_told_apart_otherwise_than_by_colour(page):
    page.evaluate(CALL, ["POST", "/api/mentions", {"text": "Lu et approuvé"}])
    for theme in ("sombre", "clair"):
        if page.evaluate("document.documentElement.dataset.theme") != theme:
            page.locator("#btn-theme").click()
        if not view(page).locator("#e58-forget-signature").is_visible():
            open_view(page)
        expect(view(page).get_by_role("button", name="Oublier la signature")).to_be_disabled()
        expect(view(page).get_by_role("button", name="Oublier les mentions")).to_be_enabled()
        look = """(b) => { const s = getComputedStyle(b);
          return {frame: s.boxShadow, line: s.outlineStyle, fill: s.backgroundColor}; }"""
        off = view(page).locator("#e58-forget-signature").evaluate(look)
        on = view(page).locator("#e58-forget-mentions").evaluate(look)
        # the active one keeps the frame of .btn, the disabled one a dashed line and no frame
        assert on["frame"] != "none" and on["line"] == "none", (theme, on)
        assert off["frame"] == "none" and off["line"] == "dashed", (theme, off)

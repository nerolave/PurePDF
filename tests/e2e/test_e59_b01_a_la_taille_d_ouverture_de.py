"""Step 59, validator t1 (ergonomics): at the size the application opens with (1280 x 860,
app/window.py), the view « Options » does not show everything on one page.

The human chose « Maquette A » because everything is visible on one page (B folded its sections). In
the window the application opens with, the view scrolls: the end of « Gardé sur ce PC » (« Style du
texte ») and the link « Réinitialiser les options » sit under the bottom of the part of the panel that
shows the view, above the box « Messages ». Expected: every line of the view and the link visible
without scrolling at that size.
"""

from __future__ import annotations

from playwright.sync_api import expect

from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401 - autouse: never the real folder of the preferences

MEASURE = """() => {
  const link = document.getElementById('e58-reset-all');
  let box = link.parentElement;
  while (box && !/auto|scroll/.test(getComputedStyle(box).overflowY)) box = box.parentElement;
  const shown = box.getBoundingClientRect();
  const hidden = [...document.querySelectorAll('#panel-slot .e59-row, #e58-reset-all')]
    .filter((e) => e.getClientRects().length && e.getBoundingClientRect().bottom > shown.bottom + 0.5)
    .map((e) => (e.querySelector('.e59-name') || e).textContent);
  return {top: box.scrollTop, shownBottom: shown.bottom, hidden};
}"""


def test_the_whole_view_shows_without_scrolling_in_the_window_the_application_opens_with(page):
    page.set_viewport_size({"width": 1280, "height": 860})
    page.get_by_role("navigation", name="Tâches").get_by_role("button", name="Options", exact=True).click()
    view = page.locator("#panel-slot")
    expect(view.get_by_role("heading", name="Gardé sur ce PC")).to_be_attached()
    expect(view.locator("#e58-forget-mentions-state")).not_to_contain_text("lecture")
    got = page.evaluate(MEASURE)
    # precondition, read apart: the view is shown from its top
    assert got["top"] == 0, got
    assert got["hidden"] == [], (
        f"at 1280 x 860 these lines sit under the visible part of the view (bottom {got['shownBottom']}): "
        f"{got['hidden']}")

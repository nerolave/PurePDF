"""Step 09, style pass of lot A: on the empty screen the zoom pill starts with a separator that
separates nothing.

Mock-up (src/B.html, ``<div class="float zoom">``): the pill reads, from the left, the place
("Page 1 / 6"), a separator ``.vsep``, zoom out, the factor, zoom in, a separator, "Ajuster à la
largeur": a separator always sits between two things.
The application, with no document open, hides the place (#zoom-where) but keeps the separator
that follows it: the pill starts with a vertical line, 8 px from its left edge, before the
disabled zoom buttons.

Expected: with no document open, the first and the last visible thing of the zoom pill are not
a separator (or the pill is not shown at all).
"""

from __future__ import annotations

import test_e09_captures_aide as aide

_PILL = """(selector) => {
  const pill = document.querySelector(selector);
  if (!pill || !pill.getClientRects().length) return null;
  return Array.from(pill.children).filter((e) => e.getClientRects().length)
    .map((e) => (e.classList.contains('vsep') ? 'separator' : e.id || e.className || e.tagName));
}"""


def test_zoom_pill_of_the_empty_screen_has_no_leading_separator(page, browser):
    page.set_viewport_size({"width": 1440, "height": 900})
    # precondition: no document, the empty screen is shown
    page.locator("#empty-state").wait_for(state="visible")
    context = browser.new_context(viewport={"width": 1440, "height": 900}, reduced_motion="reduce")
    refused = aide.guard_mockup(context)
    try:
        mock = context.new_page()
        aide.open_mockup(mock, "principal", "clair")
        want = mock.evaluate(_PILL, ".float.zoom")
    finally:
        context.close()
    assert not refused, f"the mock-up made requests: {refused}"
    assert want and want[0] != "separator" and want[-1] != "separator", f"mock-up: {want}"
    got = page.evaluate(_PILL, "#zoom-pill")
    if got is None:
        return
    assert got[0] != "separator" and got[-1] != "separator", (
        f"the zoom pill of the empty screen reads {got}: a separator at one end; "
        f"the pill of the mock-up reads {want}")

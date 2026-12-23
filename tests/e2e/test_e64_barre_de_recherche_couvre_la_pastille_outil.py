"""Step 64, ergonomics validator t1: the bar of « Rechercher » (Ctrl+F) covers the pill of the tool
in use, « Quitter » included.

With « Texte » of Ajouter chosen, its pill (#tool-pill: the name of the tool and « Quitter ») sits at
the top centre of the page area. Ctrl+F opens #find-bar at the top right of the same area, at the
same height and above it (z-index 7 of recherche.js against the pill): at 1280 x 800 the bar spans
207 to 884 px and the pill 307 to 738 px, so the centre of « Quitter » hits « Précédent » of the
bar. Measured also at 1440, 1100 and 900 px: « Quitter » is never reached. Step 64 placed the banner
of the engine under both pills (core.js, placeStuck), whose comment says they stay visible and
reachable; the two pills themselves still overlap.

Expected: with the bar of « Rechercher » open, « Quitter » of the pill of the tool stays visible
and a click at its centre reaches it.
Since step 86 the bar is the field of the top bar, out of the page area.
"""

from __future__ import annotations

import pymupdf
import pytest
from playwright.sync_api import expect

from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401

_HIT = """() => { const b = [...document.querySelectorAll('#tool-pill button')].find((x) =>
    x.getClientRects().length && x.textContent.includes('Quitter'));
  if (!b) return null;
  const r = b.getBoundingClientRect();
  const top = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
  return {reached: !!top && (top === b || b.contains(top)), top: top && (top.id || String(top.className))}; }"""


class PreconditionError(Exception):
    pass


def test_the_bar_of_rechercher_leaves_quitter_of_the_tool_reachable(page, ui):
    try:
        page.set_viewport_size({"width": 1280, "height": 800})
        doc = pymupdf.open()
        doc.new_page().insert_text((72, 72), "page 1")
        ui.open_bytes(page, "a.pdf", doc.tobytes())
        ui.wait_open(page, "a.pdf", 1)
        ui.command(page, "Texte").click()
        expect(page.locator("#tool-pill")).to_be_visible()
        before = page.evaluate(_HIT)
        if not before or not before["reached"]:
            raise PreconditionError(f"« Quitter » of the pill is not reached before Ctrl+F: {before}")
        page.keyboard.press("Control+f")
        expect(page.locator("#find-input")).to_be_focused()
        expect(page.locator("#tool-pill")).to_be_visible()
    except AssertionError as e:
        raise PreconditionError(str(e)) from e
    page.wait_for_timeout(200)
    during = page.evaluate(_HIT)
    assert during and during["reached"], (
        f"the bar of « Rechercher » covers the pill of the tool: the centre of « Quitter » hits {during}")

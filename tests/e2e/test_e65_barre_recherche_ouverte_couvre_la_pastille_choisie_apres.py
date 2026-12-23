"""Step 65, ergonomics validator t1: the bar of « Rechercher » opened first still covers the pill
of a tool chosen after it, « Quitter » included.

Close to B29 (64/B26), fixed by this step for the order « tool, then Ctrl+F »: recherche.js places
the bar under the pill when it opens. In the other order (Ctrl+F, a search, then « Texte » of
Ajouter chosen), the pill appears at the top centre of the page area while the bar stays at its
place (1280 x 800: bar 207 to 884 px, pill 307 to 737 px, both from y 60 to 102), above it: the
name of the tool and « Quitter » are hidden and a click at the centre of « Quitter » lands on the
bar. Expected: with both shown, « Quitter » of the pill stays visible and a click at its centre
reaches it, whichever was shown first.
Since step 86 the bar is the field of the top bar, out of the page area.
"""

from __future__ import annotations

import pymupdf
from playwright.sync_api import expect

from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401

_HIT = """() => { const b = [...document.querySelectorAll('#tool-pill button')].find((x) =>
    x.getClientRects().length && x.textContent.includes('Quitter'));
  if (!b) return null;
  const r = b.getBoundingClientRect();
  const top = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
  return {width: r.width, height: r.height,
    reached: !!top && (top === b || b.contains(top)), top: top && (top.id || String(top.className))}; }"""


def test_a_tool_chosen_with_the_bar_open_keeps_quitter_reachable(page, ui):
    page.set_viewport_size({"width": 1280, "height": 800})
    doc = pymupdf.open()
    doc.new_page().insert_text((300, 30), "cible", fontsize=12)
    ui.open_bytes(page, "a.pdf", doc.tobytes())
    ui.wait_open(page, "a.pdf", 1)
    page.keyboard.press("Control+f")
    expect(page.locator("#find-input")).to_be_focused()
    page.locator("#find-input").fill("cible")
    page.keyboard.press("Enter")
    expect(page.locator(".find-cur").first).to_be_attached()
    ui.command(page, "Texte").click()
    # preconditions, read apart: both the bar and the pill are shown, « Quitter » has a box
    expect(page.locator("#tool-pill")).to_be_visible()
    expect(page.locator("#find-input")).to_be_visible()
    page.wait_for_timeout(300)
    hit = page.evaluate(_HIT)
    assert hit and hit["width"] > 0 and hit["height"] > 0, f"« Quitter » of the pill has no box: {hit}"
    assert hit["reached"], (
        f"the bar of « Rechercher », opened before the tool, covers its pill: the centre of « Quitter » hits {hit}")

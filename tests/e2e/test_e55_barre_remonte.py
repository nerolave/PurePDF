"""Step 55, point 10 (defect B13 of step 49): the bar « Rechercher » gone low did not come back up
when the room came back (the panel closed after the search).

Defect: recherche.js placed the bar (placeBar) only at a search, an Entrée, the zoom or a bubble of
message. In a window of 1100 x 800 with the panel open, the bar wraps on two lines and covers an
occurrence in the header of page 1: it goes low. The panel closed, the bar fits on one line and
would no longer cover the occurrence at the top, yet it stayed low until the next Entrée.

Expected: the bar goes back to the top as soon as the room allows it, without any key, the
occurrence still out from under it.
"""

from __future__ import annotations

import pymupdf
from playwright.sync_api import expect

from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401 - autouse: never the real folder of the preferences
from volet_droit import toggle_panel


def _doc() -> bytes:
    doc = pymupdf.open()
    for n in range(3):
        p = doc.new_page(width=595, height=842)
        if n == 0:
            p.insert_text((330, 30), "En-tete du rapport annuel : cible", fontsize=11)
        for i in range(24):
            p.insert_text((60, 90 + 28 * i), f"Ligne {i} du texte ordinaire pour remplir la page de mots.",
                          fontsize=13)
    data = doc.tobytes()
    doc.close()
    return data


STATE = """() => {
  const box = (e) => { const r = e.getBoundingClientRect(); return [r.left, r.top, r.right, r.bottom]; };
  const meets = (a, b) => !(a[3] <= b[1] || a[1] >= b[3] || a[2] <= b[0] || a[0] >= b[2]);
  const bar = document.getElementById('find-bar');
  const hit = box(document.querySelector('.find-hit.find-cur'));
  return {low: bar.classList.contains('find-low'), bar: box(bar), hit, covered: meets(hit, box(bar)),
          volet: document.getElementById('app-frame').dataset.volet};
}"""


def test_the_low_bar_comes_back_up_when_the_panel_closes(page, ui):
    page.set_viewport_size({"width": 1100, "height": 800})
    ui.open_bytes(page, "entete.pdf", _doc())
    ui.wait_open(page, "entete.pdf", 3)
    if page.locator("#app-frame").get_attribute("data-volet") == "ferme":
        toggle_panel(page)
    expect(page.locator("#app-frame")).not_to_have_attribute("data-volet", "ferme")
    page.locator("#viewer").evaluate("v => { v.scrollTop = 0; }")

    page.locator("#viewer").focus()
    page.keyboard.press("Control+f")
    page.locator("#find-input").fill("cible")
    expect(page.locator("#find-count")).to_have_text("1 sur 1")
    page.wait_for_timeout(400)   # a scroll or a move of the bar asked by the search, if any, has run
    before = page.evaluate(STATE)
    assert before["low"] and not before["covered"], f"precondition: the bar went low, the occurrence free: {before}"

    toggle_panel(page)
    expect(page.locator("#app-frame")).to_have_attribute("data-volet", "ferme")
    page.wait_for_timeout(600)   # the panel closed and the page laid out again
    after = page.evaluate(STATE)
    assert not after["covered"], f"the bar covers the occurrence: {after}"
    assert not after["low"], f"the room came back, the bar stays low: {before} -> {after}"

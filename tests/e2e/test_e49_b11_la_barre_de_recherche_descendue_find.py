"""Step 49, the bar « Rechercher » gone low (class find-low, round 3) covers the bubble of the last message.

Defect: when the bar goes low above the zoom pill (an occurrence in the header of page 1 that no
scroll brings out from under it at the top), it sits exactly where the bubble of the last message
(#toast-slot, right 18px, bottom 70px, z-index 6) shows when the panel is closed; the bar
(z-index 7) is drawn over it. « Opération annulée : rotation des pages. » after a click on
« Annuler » is not seen; an error message would be hidden the same way.

How a user gets there: 700 x 700 window, the panel closed, a document whose page 1 carries the word
in its header, page 3 turned, Ctrl+F, the word typed, then a click on « Annuler ».

Expected: the bubble of the message stays readable (not under the bar) while the current
occurrence stays out from under the bar too (B10). Since step 85 the messages are banners at the
top of the page area, away from the bar gone low. Since step 86 the bar is the field of the top bar.
"""

from __future__ import annotations

import re

import pymupdf
from playwright.sync_api import expect
from volet_droit import toggle_panel


def _doc() -> bytes:
    doc = pymupdf.open()
    for n in range(3):
        p = doc.new_page(width=595, height=842)
        if n == 0:
            p.insert_text((330, 18), "En-tete du rapport annuel : cible", fontsize=11)
        for i in range(24):
            p.insert_text((60, 90 + 28 * i), f"Ligne {i} du texte ordinaire pour remplir la page de mots.",
                          fontsize=13)
        if n == 2:
            p.insert_text((330, 834), "Pied de page du rapport : cible", fontsize=11)
    data = doc.tobytes()
    doc.close()
    return data


SEEN = """() => {
  const box = (e) => { const r = e.getBoundingClientRect(); return [r.left, r.top, r.right, r.bottom]; };
  const meets = (a, b) => !(a[3] <= b[1] || a[1] >= b[3] || a[2] <= b[0] || a[0] >= b[2]);
  const bar = box(document.querySelector('.find-field'));
  const toast = [...document.querySelectorAll('#toast-slot .toast')].pop();  // the last message
  const hit = box(document.querySelector('.find-hit.find-cur'));
  const t = toast ? box(toast) : null;
  return {bar, toast: t, text: toast ? toast.textContent : null, hit,
          toastCovered: !!t && meets(t, bar), hitCovered: meets(hit, bar)};
}"""


def test_the_low_bar_never_hides_the_bubble_of_the_last_message(page, ui):
    page.set_viewport_size({"width": 700, "height": 700})
    ui.open_bytes(page, "entete.pdf", _doc())
    ui.wait_open(page, "entete.pdf", 3)

    # a change to undo: page 3 turned by the panel « Pages », then the panel closed
    page.locator('.thumb[data-page="2"]').click()
    expect(page.locator('.thumb[data-page="2"]')).to_have_class(re.compile(r"\bis-sel\b"))
    page.get_by_role("button", name="Tourner à droite").first.click()
    expect(page.locator("#btn-undo")).to_be_enabled()
    toggle_panel(page)
    expect(page.locator("#app-frame")).to_have_attribute("data-volet", "ferme")
    page.locator("#viewer").evaluate("v => { v.scrollTop = 0; }")

    page.locator("#viewer").focus()
    page.keyboard.press("Control+f")
    page.locator("#find-input").fill("cible")
    expect(page.locator("#find-count")).to_have_text("1 sur 2")
    page.keyboard.press("Enter")   # the passage chosen, the panel closed (step 86)
    expect(page.locator("#find-panel")).to_be_hidden()
    page.wait_for_timeout(400)   # a scroll or a move of the bar asked by the search, if any, has run

    page.locator("#btn-undo").click()
    bubble = page.locator("#toast-slot .toast").last
    # precondition, read apart: the message of the undo is in the bubble
    expect(bubble).to_contain_text("Opération annulée")
    page.wait_for_timeout(300)

    seen = page.evaluate(SEEN)
    assert not seen["hitCovered"], f"the bar covers the current occurrence: {seen}"
    assert not seen["toastCovered"], f"the search bar covers the message bubble: {seen}"

"""Step 49, recette points 3 and 6: after an operation that changes the document, the current
occurrence ends under the bar « Rechercher ».

Defect: the fix of B10 (round 3) moves the bar low only inside reveal(), which runs for the first
search and for Entrée or Maj+Entrée. When an operation changes the document, the search is made
again from the page kept (recherche.js, Editor.on("change") then restart(page)), without reveal():
the bar stays where it was. Page 1 turned, the word of its header is found on the right edge, out
from under the bar at the top; a click on « Annuler » puts page 1 back upright, the word back in
the header at scrollTop 0, and the bar at the top covers it, as in B10, with nothing that moves.
Distinct from B10: B10 was reached by the first search or by Entrée, which now move the bar; here
the path is a change of the document, which does not.

How a user gets there: 700 x 700 window, a document whose page 1 carries the word in its header,
« Tourner à droite » on page 1, Ctrl+F, the word typed, then « Annuler » (Ctrl+Z or the button).

Expected: the current occurrence is never under the bar (B10), after a change of the document too.
Since step 86 the bar is the field of the top bar.
"""

from __future__ import annotations

import re

import pymupdf
from playwright.sync_api import expect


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
  const cur = document.querySelector('.find-hit.find-cur');
  const hit = cur ? box(cur) : null;
  return {bar, hit, page: cur ? cur.closest('.page-slot').dataset.page : null,
          rotation: Editor.state.doc.pages[0].rotation,
          scrollTop: document.getElementById('viewer').scrollTop,
          count: document.getElementById('find-count').textContent,
          hitCovered: !!hit && meets(hit, bar)};
}"""


def test_the_current_occurrence_is_not_under_the_bar_after_an_undo(page, ui):
    page.set_viewport_size({"width": 700, "height": 700})
    ui.open_bytes(page, "entete.pdf", _doc())
    ui.wait_open(page, "entete.pdf", 3)
    expect(page.locator('.thumb[data-page="0"]')).to_have_class(re.compile(r"\bis-sel\b"))
    page.get_by_role("button", name="Tourner à droite").first.click()
    expect(page.locator("#btn-undo")).to_be_enabled()
    page.locator("#viewer").evaluate("v => { v.scrollTop = 0; }")

    page.locator("#viewer").focus()
    page.keyboard.press("Control+f")
    page.locator("#find-input").fill("cible")
    expect(page.locator("#find-count")).to_have_text("1 sur 2")
    page.keyboard.press("Enter")   # the passage chosen, the panel closed (step 86)
    expect(page.locator("#find-panel")).to_be_hidden()
    page.wait_for_timeout(400)
    before = page.evaluate(SEEN)
    # precondition, read apart: page 1 turned, its occurrence current and out from under the bar
    assert before["page"] == "0" and not before["hitCovered"], before

    page.locator("#btn-undo").click()
    expect(page.locator("#btn-redo")).to_be_enabled()
    expect(page.locator("#find-count")).to_have_text("1 sur 2")
    page.wait_for_timeout(600)   # the search made again, a scroll or a move of the bar, if any, has run
    seen = page.evaluate(SEEN)
    assert seen["page"] == "0", seen
    assert not seen["hitCovered"], f"after « Annuler », the bar covers the current occurrence: {seen}"

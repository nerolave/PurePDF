"""Step 49, recette point 3 (« la page défile pour la montrer »), the limit left by the fix of B08.

Defect: in a narrow window (1100 x 800 or 960 x 1040, the panel « Pages » open as it is by default)
the bar « Rechercher » wraps on two lines and reaches lower than the top padding of #viewer (66 px).
An occurrence in the header of the first page, at scrollTop 0, stays under the bar: reveal()
(recherche.js) cannot scroll higher than the top of the document, so the bar covers it.

How a user gets there: he opens a document whose first page carries the word in its header,
presses Ctrl+F, types the word, then Entrée to go through the occurrences.

Expected: the current occurrence is never under the bar and always inside the visible area of
#viewer, the first one in the header of page 1 as the last one in the footer of the last page.

Since step 86 the field is in the top bar and its panel, open while the text is typed, lies over the
page: Entrée goes to the passage and closes the panel, and nothing lies over the page any more.
"""

from __future__ import annotations

import pymupdf
import pytest
from playwright.sync_api import expect

HEADER_Y = 18     # baseline of the header line, in points from the top of page 1
FOOTER_Y = 834    # baseline of the footer line of the last page (height 842)


def _doc() -> bytes:
    doc = pymupdf.open()
    for n in range(3):
        p = doc.new_page(width=595, height=842)
        if n == 0:
            p.insert_text((330, HEADER_Y), "En-tete du rapport annuel : cible", fontsize=11)
        for i in range(24):
            p.insert_text((60, 90 + 28 * i), f"Ligne {i} du texte ordinaire pour remplir la page de mots.",
                          fontsize=13)
        if n == 2:
            p.insert_text((330, FOOTER_Y), "Pied de page du rapport : cible", fontsize=11)
    data = doc.tobytes()
    doc.close()
    return data


SEEN = """() => {
  const h = document.querySelector('.find-hit.find-cur').getBoundingClientRect();
  const b = document.querySelector('.find-field').getBoundingClientRect();
  const v = document.getElementById('viewer');
  const vr = v.getBoundingClientRect();
  return {hit: [h.left, h.top, h.right, h.bottom], bar: [b.left, b.top, b.right, b.bottom],
          view: [vr.left, vr.top, vr.left + v.clientWidth, vr.top + v.clientHeight],
          covered: !(h.bottom <= b.top || h.top >= b.bottom || h.right <= b.left || h.left >= b.right),
          inside: h.top >= vr.top && h.bottom <= vr.top + v.clientHeight
                  && h.left >= vr.left && h.right <= vr.left + v.clientWidth,
          count: document.getElementById('find-count').textContent};
}"""


def _check(page, label):
    page.wait_for_timeout(400)   # a scroll or a move of the bar asked by the search, if any, has run
    seen = page.evaluate(SEEN)
    assert not seen["covered"], f"{label}: the bar covers the current occurrence: {seen}"
    assert seen["inside"], f"{label}: the current occurrence is out of the visible area: {seen}"


@pytest.mark.parametrize("size", [(1100, 800), (960, 1040)], ids=["1100x800", "960x1040"])
def test_an_occurrence_in_the_header_of_page_one_is_never_under_the_bar(page, ui, size):
    page.set_viewport_size({"width": size[0], "height": size[1]})
    ui.open_bytes(page, "entete.pdf", _doc())
    ui.wait_open(page, "entete.pdf", 3)
    assert page.evaluate("() => document.getElementById('viewer').scrollTop") == 0

    page.locator("#viewer").focus()
    page.keyboard.press("Control+f")
    page.locator("#find-input").fill("cible")
    expect(page.locator("#find-count")).to_have_text("1 sur 2")

    # precondition, read apart: at scrollTop 0 the word of the header sits under the panel
    pre = page.evaluate("""(y) => {
      const s = document.querySelector('.page-slot[data-page="0"]').getBoundingClientRect();
      const b = document.getElementById('find-panel').getBoundingClientRect();
      const z = Editor.state.zoom;
      return {wordTop: s.top + (y - 11) * z, wordRight: s.left + 520 * z, bar: [b.left, b.top, b.right, b.bottom]};
    }""", HEADER_Y)
    assert pre["bar"][1] < pre["wordTop"] < pre["bar"][3] and pre["wordRight"] > pre["bar"][0], pre

    page.keyboard.press("Enter")
    expect(page.locator("#find-panel")).to_be_hidden()
    expect(page.locator("#find-count")).to_have_text("1 sur 2")
    _check(page, "first occurrence, header of page 1")

    page.keyboard.press("Enter")
    expect(page.locator("#find-count")).to_have_text("2 sur 2")
    _check(page, "second occurrence, footer of the last page")

    page.keyboard.press("Enter")
    expect(page.locator("#find-count")).to_have_text("1 sur 2")
    _check(page, "back to the header of page 1")

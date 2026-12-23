"""Step 49, recette point 3 and the ergonomics of the bar, found by the ergonomics pass of turn 2.

Defect: in a window narrower than about 1200 px (1100 x 800 here, the panel « Pages » open as it
is by default), the bar « Rechercher » wraps on two lines and reaches about 140 px from the top
of the window, below the top padding of #viewer (66 px under its top). An occurrence that sits
in the band between that padding and the bottom of the bar is judged « in view » by reveal()
(recherche.js), so the page does not scroll, and the bar covers the current occurrence: the point
at the middle of its highlight belongs to the bar (#find-next or #find-bar), not to the page.

How a user gets there: he scrolls the document with the wheel so that a line sits just under
the top of the reading area, then presses Ctrl+F and types a word of that line.

Expected (point 3): « la page défile pour la montrer »; the bar never covers the occurrence it
shows. Any fix holds this test: a scroll that brings the occurrence out of the bar, a bar that
does not wrap or moves aside, an in-view check that counts the bar.

Since step 86 the bar is a field of the top bar, out of the page area, and its panel lies over the
page while it is open: the occurrence shown goes under the panel, where the page has the room.
"""

from __future__ import annotations

import pymupdf
from playwright.sync_api import expect

WORD_LINE = 8


def _doc() -> bytes:
    doc = pymupdf.open()
    for n in range(3):
        p = doc.new_page(width=595, height=842)
        for i in range(26):
            word = "cible" if (n == 1 and i in (WORD_LINE, 20)) else "texte"
            p.insert_text((290, 80 + 28 * i), f"Ligne {i} du {word} ordinaire pour remplir la page de mots.",
                          fontsize=13)
    data = doc.tobytes()
    doc.close()
    return data


def _box(page, selector):
    return page.evaluate("""(sel) => { const r = document.querySelector(sel).getBoundingClientRect();
      return [r.left, r.top, r.right, r.bottom]; }""", selector)


def test_the_bar_never_covers_the_occurrence_it_shows_in_a_narrower_window(page, ui):
    page.set_viewport_size({"width": 1100, "height": 800})
    ui.open_bytes(page, "deux.pdf", _doc())
    ui.wait_open(page, "deux.pdf", 3)

    # where the bar sits when open, read before any search
    page.locator("#viewer").focus()
    page.keyboard.press("Control+f")
    page.locator("#find-input").fill("cible")
    expect(page.locator("#find-hits [role=option]")).to_have_count(2)
    bar = _box(page, "#find-panel")
    page.keyboard.press("Escape")
    expect(page.locator("#find-panel")).to_be_hidden()
    page.locator("#viewer").evaluate("v => { v.scrollTop = 0; }")

    # the user scrolls with the wheel so that the line of the word sits just above the bottom of the bar
    slot = page.evaluate("""() => ({top: document.querySelector('.page-slot[data-page="1"]').getBoundingClientRect().top,
                                     zoom: Editor.state.zoom})""")
    word_top = (80 + 28 * WORD_LINE - 13) * slot["zoom"]
    delta = slot["top"] + word_top - (bar[3] - 14)
    vb = page.locator("#viewer").bounding_box()
    page.mouse.move(vb["x"] + vb["width"] / 2, vb["y"] + vb["height"] / 2)
    page.mouse.wheel(0, delta)
    page.wait_for_function("(d) => Math.abs(document.getElementById('viewer').scrollTop - d) < 2", arg=delta)

    # precondition, read apart: the word is now in the band of the bar, inside the reading area
    word_y = page.evaluate("""() => document.querySelector('.page-slot[data-page="1"]').getBoundingClientRect().top""") \
        + word_top
    assert bar[1] < word_y < bar[3], (bar, word_y)

    page.locator("#viewer").focus()
    page.keyboard.press("Control+f")
    page.locator("#find-input").fill("cible")
    expect(page.locator("#find-count")).to_have_text("1 sur 2")
    page.wait_for_timeout(400)   # a scroll asked by the search, if any, has run

    seen = page.evaluate("""() => {
      const h = document.querySelector('.find-hit.find-cur').getBoundingClientRect();
      const b = document.getElementById('find-panel').getBoundingClientRect();
      const at = document.elementFromPoint((h.left + h.right) / 2, (h.top + h.bottom) / 2);
      return {hit: [h.left, h.top, h.right, h.bottom], bar: [b.left, b.top, b.right, b.bottom],
              covered: !(h.bottom <= b.top || h.top >= b.bottom || h.right <= b.left || h.left >= b.right),
              at: at ? (at.id || at.className || at.tagName) : null};
    }""")
    assert not seen["covered"], f"the bar covers the current occurrence: {seen}"

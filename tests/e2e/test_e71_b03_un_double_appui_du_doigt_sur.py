"""Step 71, defect: a double tap of the finger on a word no longer selects the word.

Recipe: .claude/conv/editeur-pdf/recettes/71.md, point 7 (a tap keeps its effect of today) and
point 2 (the finger selects text under « Sélectionner »). Before the step, a double tap on a word
gave the page the mousedown of the browser with ``detail`` 2, and selection.js selected the word,
as a double click of the mouse does (checked on main: selection « un »). Since the step, main.js
tells every press of the finger as a mousedown made up with ``detail: 1``; selection.js takes it
(the press is on a word), so the browser sends no mouse event of its own and the second tap is
never a double: nothing is selected.

Expected: a double tap on a word selects that word, as a double click of the mouse does.
"""

from __future__ import annotations

import pymupdf

from fixtures import e33_pdfs as F
from test_e71_glisser_au_doigt import centre, finger_page, open_doc, tap  # noqa: F401


def _pdf() -> bytes:
    doc = pymupdf.open()
    for i in range(3):
        doc.new_page().insert_text((72, 100), f"Feuille{i + 1} un deux trois", fontsize=20)
    return doc.tobytes()


def test_a_double_tap_on_a_word_selects_the_word(finger_page, ui):
    page = finger_page
    open_doc(page, ui, _pdf(), "mots.pdf", 3)
    F.wait_layer(page, 0)
    word = F.words(page).nth(1)
    text = word.inner_text().strip()
    c = centre(word.bounding_box())
    # precondition, read apart: the double click of the mouse selects that word
    page.mouse.dblclick(*c)
    page.wait_for_timeout(300)
    assert page.evaluate("String(getSelection())").strip() == text == "un"
    page.evaluate("getSelection().removeAllRanges()")
    assert page.evaluate("String(getSelection())") == ""

    tap(page, *c)
    page.wait_for_timeout(80)
    tap(page, *c)
    page.wait_for_timeout(500)
    selected = page.evaluate("String(getSelection())").strip()
    assert selected == text, f"a double tap on « {text} » selected {selected!r}"

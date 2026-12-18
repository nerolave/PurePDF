"""Step 72, point 3, selection.js: a selection of words slid by a finger, then given up by a second
finger, leaves the selection of before the first finger as it was.

Recipe: .claude/conv/editeur-pdf/recettes/72.md, point 3: when a second finger lands, the gesture of
one finger in progress stops « sans rien poser, déplacer ni sélectionner de plus ». The rule of the
step: a mouseup marked noTap gives back the state of before the gesture. Before the fix the press of
the first finger had already replaced the selection by a caret, and the mousemove back to the press
left that caret: the words selected before were lost. The fingers are Chromium's.
"""

from __future__ import annotations

import pymupdf
from playwright.sync_api import expect

from fixtures import e33_pdfs as F
from test_e71_glisser_au_doigt import finger_page, open_doc  # noqa: F401
from test_e72_b07_un_cadre_de_texte_pousse_au import _one_then_two
from test_e72_pincer import zoom


def _pdf() -> bytes:
    doc = pymupdf.open()
    doc.new_page(width=595, height=842).insert_text((72, 120), "Alpha Beta Gamma Delta Epsilon", fontsize=20)
    return doc.tobytes()


def _selected(page) -> str:
    return "".join(page.evaluate("String(window.getSelection())").split())


def test_a_selection_slid_by_a_finger_then_given_up_keeps_the_words_selected_before(finger_page, ui):
    page = finger_page
    open_doc(page, ui, _pdf(), "mots.pdf", 1)
    expect(page.locator("#btn-select")).to_have_attribute("aria-pressed", "true")
    F.wait_layer(page, 0)
    words = F.words(page)
    expect(words.nth(4)).to_be_visible()
    # the selection of before: a word chosen by a double click of the mouse
    w = words.nth(4).bounding_box()
    page.mouse.dblclick(w["x"] + w["width"] / 2, w["y"] + w["height"] / 2)
    before = _selected(page)
    assert before == "".join(words.nth(4).inner_text().split()), before
    a, b = words.nth(0).bounding_box(), words.nth(2).bounding_box()
    zoom0 = zoom(page)
    _one_then_two(page, (a["x"] + 1, a["y"] + a["height"] / 2),
                  (b["x"] + b["width"] - 1, b["y"] + b["height"] / 2))
    assert zoom(page) > zoom0 * 1.5, (zoom0, zoom(page))
    assert _selected(page) == before, (before, _selected(page))

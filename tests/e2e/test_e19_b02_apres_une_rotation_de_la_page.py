"""Defect B02 of step 19 (ergonomics, recette points 4 and 10): after the page is turned, the
case of a text of the editor reopened beside the text, not at its place, and the view jumped.

A text is laid on a straight page, then the page is turned a quarter to the right: the
text turns with the page (it is shown vertical). A click on it reopened its case horizontal
to the right of the text (case [644, 252, 796, 285], text [617, 252, 637, 400]), without
covering any of it, while its old drawing was hidden under the cover, and the view scrolled
by 118 pixels: on screen the text seemed to jump beside its place for the time of the
retouch, and a move by the handle « Déplacer » was aimed from a place the text is not at.

Expected (recette 4, « rouvre sa case à sa place », without a jump of the view): the case
reopened lies on the place of the text as it is shown on the turned page (its rectangle
covers most of the rectangle of the text), the view does not scroll, and « Valider »
without a change keeps the text where it was (point 10).
"""

from __future__ import annotations

import pytest
from playwright.sync_api import expect

import test_e19_texte_reeditable as T


def _box(page, selector):
    b = page.locator(selector).bounding_box()
    return (b["x"], b["y"], b["x"] + b["width"], b["y"] + b["height"])


def _scroll(page):
    return page.evaluate("[document.getElementById('viewer').scrollLeft, document.getElementById('viewer').scrollTop]")


@pytest.mark.parametrize("command,rotation", [("Tourner à droite", 90), ("Tourner à gauche", 270)])
def test_case_reopened_after_a_rotation_covers_the_text(page, ui, command, rotation):
    T._open(page, ui)
    T._add(page, ui, "Avant rotation", 0.3, 0.3)
    ui.command(page, command).click()
    page.wait_for_function(f"Editor.state.doc.pages[0].rotation === {rotation}")
    obj = T._one(page, "Avant rotation")
    # precondition, read apart: the text was laid before the rotation (it turned with the page)
    if obj["settings"]["rotation"] != 0 or T._doc(page)["pages"][0]["rotation"] != rotation:
        raise RuntimeError(f"precondition: text rotation {obj['settings']['rotation']}, "
                           f"page rotation {T._doc(page)['pages'][0]['rotation']}")
    T._hover(page, obj)
    page.wait_for_timeout(300)
    before = _scroll(page)
    page.mouse.click(*T._centre(page, obj))
    expect(page.get_by_label(T.AREA)).to_have_js_property("value", "Avant rotation")
    page.wait_for_timeout(500)
    assert _scroll(page) == before, f"the view scrolled from {before} to {_scroll(page)}"
    text = T._shown_box(page, obj)
    case = _box(page, "#viewer " + T.BLOCK + " .e27-input")
    common = (max(0, min(case[2], text[2]) - max(case[0], text[0]))
              * max(0, min(case[3], text[3]) - max(case[1], text[1])))
    area = (text[2] - text[0]) * (text[3] - text[1])
    assert common > 0.6 * area, (f"the case {[round(v) for v in case]} does not lie on the text "
                                 f"{[round(v) for v in text]}")
    page.keyboard.press("Control+Enter")
    expect(page.locator(T.BLOCK)).to_have_count(0)
    assert T._one(page, "Avant rotation")["settings"] == obj["settings"]

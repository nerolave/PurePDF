"""Step 24, B01 (recipe point 8): Ctrl+Z after an application of the format painter gives back
the alignment and the line height of the block, not only its text and styles; Ctrl+Y applies
them again.

The painter is copied in a block of page 1 (aligned left, line height 1.2) and applied in a
block of page 2 (centred, line height 1.6, tests/fixtures/e24_pdfs.py), so that the paragraph
part of the application changes the block and its undo can be seen.
"""

from __future__ import annotations

from playwright.sync_api import expect

import test_e24_pinceau_page as h

ARIAL = "page:ArialMT"
BOLD_RED = {"font": h.BOLD, "size": 14, "bold": "true", "color": "#cc1a1a"}


def _paragraph(page):
    t = h.bar(page)
    return {"left": t.get_by_role("button", name="Aligner à gauche").get_attribute("aria-pressed"),
            "centre": t.get_by_role("button", name="Centrer").get_attribute("aria-pressed"),
            "line": float(t.get_by_label("Interligne").input_value()),
            "css": h.zone(page).evaluate("e => [getComputedStyle(e).textAlign, e.style.lineHeight]")}


def test_undo_gives_back_alignment_and_line_height(page, ui):
    h.open_doc(page, ui)
    h.tool(page, ui, "Modifier le paragraphe")
    h.open_block(page, 0, "Une phrase")
    h.click_char(page, "Important", 3)
    h.brush(page).click()
    h.bar(page).get_by_role("button", name="Annuler", exact=True).click()
    expect(h.zone(page)).to_have_count(0)
    h.goto(page, 1)
    h.open_block(page, 1, "Le paragraphe cible")
    before = _paragraph(page)
    styles = h.span(page, "cible")
    if before != {"left": "false", "centre": "true", "line": 1.6, "css": ["center", "1.6"]} or \
            styles["font"] != ARIAL or styles["color"] != "#000000":
        raise RuntimeError(f"unexpected decor: {before!r} {styles!r}")
    h.click_char(page, "cible", 2)
    got = h.span(page, "cible")
    applied = _paragraph(page)
    if {k: got[k] for k in BOLD_RED} != BOLD_RED or applied != {"left": "true", "centre": "false", "line": 1.2,
                                                                 "css": ["left", "1.2"]}:
        raise RuntimeError(f"the painter did not apply: {got!r} {applied!r}")
    page.keyboard.press("Control+z")
    assert (_paragraph(page), h.span(page, "cible")) == (before, styles)
    page.keyboard.press("Control+y")
    assert _paragraph(page) == applied
    assert {k: h.span(page, "cible")[k] for k in BOLD_RED} == BOLD_RED

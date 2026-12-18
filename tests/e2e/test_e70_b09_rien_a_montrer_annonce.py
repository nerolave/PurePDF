"""Step 70, B09 (reported by step 69): in « Détails », a script without a place on a page (the
opening of the document, an action of a page) chosen by the keyboard added the sentence « rien à
montrer » to the name of its button, announced to no screen reader. Expected: the sentence goes
into a region ``aria-live="polite"`` of the details; the visible sentence does not change.
"""

from __future__ import annotations

import pymupdf
from playwright.sync_api import expect

from test_e69_javascript_page import _details_from_banner, _open

OPENING = "Ce script n'agit pas à un endroit d'une page (ouverture du document, document) : rien à montrer."
PAGE = "Ce script n'agit pas à un endroit d'une page (ouverture de la page, page 1) : rien à montrer."


def _no_place() -> bytes:
    """A script of the opening of the document and an action of the opening of page 1."""
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    page.insert_text((50, 40), "Sans endroit", fontsize=14)
    doc.xref_set_key(doc.pdf_catalog(), "OpenAction", "<</S/JavaScript/JS (var z = 1;)>>")
    doc.xref_set_key(page.xref, "AA", "<</O <</S/JavaScript/JS (var y = 2;)>> >>")
    return doc.tobytes()


def test_a_script_without_place_chosen_by_the_keyboard_is_announced_politely(page, ui):
    _open(page, ui, _no_place(), "sans-endroit.pdf")
    items = _details_from_banner(page)
    expect(items).to_have_count(2)
    live = page.locator("#js-details-live")
    expect(live).to_have_attribute("aria-live", "polite")
    opening = items.filter(has_text="ouverture du document")
    opening.focus()
    page.keyboard.press("Enter")
    expect(opening).to_have_attribute("aria-pressed", "true")
    expect(opening.locator(".js-noplace")).to_have_text(OPENING)   # the visible sentence, unchanged
    expect(live).to_have_text(OPENING)
    # the action of a page: the region says it in its turn
    of_page = items.filter(has_text="ouverture de la page")
    of_page.focus()
    page.keyboard.press(" ")
    expect(of_page.locator(".js-noplace")).to_have_text(PAGE)
    expect(live).to_have_text(PAGE)
    # chosen again: put away, the region empty
    page.keyboard.press("Enter")
    expect(of_page.locator(".js-noplace")).to_have_count(0)
    expect(live).to_have_text("")

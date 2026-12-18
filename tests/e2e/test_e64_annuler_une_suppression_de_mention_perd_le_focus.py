"""Step 64, ergonomics validator t1: « Annuler » of « Mention supprimée. », pressed at the keyboard,
sends the focus to « Date du jour », at the head of the drawer « Mes mentions ».

Entrée on « Supprimer la mention « Bon pour accord » » puts the focus on « Annuler » (the fix of
57/B04); Entrée on that « Annuler » puts the mention back at its place, but the focus then lands on
the first entry of the drawer, « Date du jour », and the user at the keyboard must Tab through the
list to come back to the mention he just restored. Distinct from 57/B04, which was the focus after
the deletion; here it is the focus after its undoing.

Expected: after « Annuler », the focus is on the restored mention « Bon pour accord » or on one of
its own buttons (« Modifier », « Supprimer », « Monter », « Descendre »), never at the head of the drawer.
"""

from __future__ import annotations

import pytest
from playwright.sync_api import expect

from fixtures import e03_pdfs
from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401

FOCUS = """() => { const a = document.activeElement; if (!a) return null;
  return (a.getAttribute('aria-label') || a.textContent || '').trim(); }"""


class PreconditionError(Exception):
    pass


def test_after_annuler_by_the_keyboard_the_focus_is_on_the_restored_mention(page, ui):
    try:
        ui.open_bytes(page, "mentions.pdf", e03_pdfs.pages_pdf())
        ui.wait_open(page, "mentions.pdf", 3)
        ui.open_task(page, "Ajouter")
        page.locator("#side").get_by_role("button", name="Mes mentions", exact=True).click()
        expect(page.locator("#panel-slot-title")).to_have_text("Mes mentions")
        drawer = page.locator("#panel-slot")
        for text in ("Lu et approuvé", "Bon pour accord", "Sans réserve"):
            drawer.get_by_label("Nouvelle mention").fill(text)
            drawer.get_by_role("button", name="Ajouter", exact=True).click()
            expect(drawer.get_by_role("button", name=text, exact=True)).to_be_visible()
        remove = drawer.get_by_role("button", name="Supprimer la mention « Bon pour accord »")
        remove.focus()
        page.keyboard.press("Enter")
        said = drawer.get_by_role("status")
        undo = said.get_by_role("button", name="Annuler", exact=True)
        expect(undo).to_be_focused()  # 57/B04 holds
        page.keyboard.press("Enter")
        expect(drawer.get_by_role("button", name="Bon pour accord", exact=True)).to_be_visible()  # restored
    except AssertionError as e:
        raise PreconditionError(str(e)) from e
    page.wait_for_timeout(300)
    focused = page.evaluate(FOCUS)
    assert focused and "Bon pour accord" in focused, (
        f"after « Annuler » the focus is on {focused!r}, not on the restored mention « Bon pour accord »")

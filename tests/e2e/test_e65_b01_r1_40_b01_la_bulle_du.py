"""Step 65, B01 (recipe point 1, origin 40/B01): the bubble of the oldest operation no longer
replaces the bubble of the undo.

The page shows a single bubble (step 11). With the panel closed, the fifth « Annuler » of a capped
history said « Opération annulée : rotation des pages. », then, a tick later, the message of the
oldest kept operation (historique.js, say by setTimeout) replaced that bubble: the undo was no
longer readable. Expected: the bubble still carries the message of the undo, and the message of
the history beside it.
"""

from __future__ import annotations

from playwright.sync_api import expect

from app.engine import document
from fixtures import e02_pdfs
from volet_droit import toggle_panel

OLDEST = ("Vous êtes revenu à la plus ancienne opération gardée\u00a0: les opérations plus anciennes ne "
          "peuvent plus être annulées.")
UNDONE = "Opération annulée"


def _revision(page):
    return page.evaluate("Editor.state.doc.revision")


def _rotate(page, ui):
    before = _revision(page)
    ui.click_command(page, "Tourner à droite")
    page.wait_for_function("(r) => Editor.state.doc && Editor.state.doc.revision !== r", arg=before)


def _undo(page):
    before = _revision(page)
    page.locator("#btn-undo").click()
    page.wait_for_function("(r) => Editor.state.doc && Editor.state.doc.revision !== r", arg=before)


def _bubble(page):
    page.wait_for_timeout(150)  # the message of the history is written after the gesture (setTimeout 0)
    return page.evaluate("() => [...document.querySelectorAll('#toast-slot .toast')].map((t) => t.textContent)")


def test_the_bubble_of_the_undo_stays_readable_beside_the_oldest_message(page, ui, monkeypatch):
    monkeypatch.setattr(document, "HISTORY_CAP", 0)
    ui.open_bytes(page, "e65.pdf", e02_pdfs.words_pdf())
    ui.wait_open(page, "e65.pdf", 5)
    for _ in range(7):
        _rotate(page, ui)
    assert page.evaluate("Editor.state.doc.undo_dropped") == 2
    toggle_panel(page)
    expect(page.locator("#app-frame")).to_have_attribute("data-volet", "ferme")
    for _ in range(4):
        _undo(page)
    _undo(page)  # the last step kept
    expect(page.locator("#btn-undo")).to_be_disabled()
    expect(page.locator("#messages > .message.info").filter(has_text=OLDEST)).to_have_count(1)
    shown = _bubble(page)
    assert len(shown) == 1, f"a single bubble is shown: {shown}"
    assert UNDONE in shown[0], f"the bubble no longer says the undo: {shown[0]!r}"
    assert OLDEST in shown[0], f"the bubble does not say the oldest operation: {shown[0]!r}"

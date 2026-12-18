"""Step 40: the history of the pages of overlay.js (undoPages, popped from the top) stays in step
with the engine once the cap dropped the oldest steps of the engine (from the bottom).

A case of « Texte » follows its page through a move; the move is undone after drops of the engine:
the case goes back with its page, and the page shown agrees with the engine.
"""

from __future__ import annotations

from playwright.sync_api import expect

import test_e19_texte_reeditable as T
import test_e21_cases_multiples as C
from app.engine import document
from fixtures import e03_pdfs
from test_e21_pages_et_historique import drag_thumb, on_page


def _engine_texts():
    with document.locked() as doc:
        return [page.get_text().strip() for page in doc]


def _wait_revision(page, before):
    page.wait_for_function("(r) => Editor.state.doc && Editor.state.doc.revision !== r", arg=before)


def test_undoing_a_move_after_drops_brings_the_case_back_with_its_page(page, ui, monkeypatch):
    monkeypatch.setattr(document, "HISTORY_CAP", 0)
    asked = C.confirms(page)
    T._open(page, ui)
    opening = _engine_texts()
    C.arm(page, ui)
    C.lay(page, 0.2, 0.2, "Sur un")
    # six rotations of page 3, which bears no case: one step of the engine dropped
    T._go(page, 2)
    for _ in range(6):
        before = page.evaluate("Editor.state.doc.revision")
        ui.click_command(page, "Tourner à droite")
        _wait_revision(page, before)
    assert page.evaluate("Editor.state.doc.undo_dropped") == 1
    # page 1 dragged after page 3: the order is 2, 3, 1, a second step dropped
    drag_thumb(page, 0, 2)
    expect(page.locator(".message.success").last).to_contain_text("déplacée")
    assert page.evaluate("Editor.state.doc.undo_dropped") == 2
    assert _engine_texts() == [opening[1], opening[2], opening[0]]
    assert on_page(page, 2) == ["Sur un"]
    # « Annuler » the move: the case back on page 1, the first page of the engine again
    before = page.evaluate("Editor.state.doc.revision")
    page.locator("#btn-undo").click()
    _wait_revision(page, before)
    assert _engine_texts() == opening
    assert on_page(page, 0) == ["Sur un"]
    assert on_page(page, 2) == []
    # « Rétablir »: moved again, the case with it
    before = page.evaluate("Editor.state.doc.revision")
    page.locator("#btn-redo").click()
    _wait_revision(page, before)
    assert _engine_texts() == [opening[1], opening[2], opening[0]]
    assert on_page(page, 2) == ["Sur un"]
    # every kept step undone: the case stays on its page, no question asked
    while page.evaluate("Editor.state.doc.can_undo"):
        before = page.evaluate("Editor.state.doc.revision")
        page.locator("#btn-undo").click()
        _wait_revision(page, before)
    assert page.evaluate("Editor.state.doc.undo_dropped") == 2
    assert on_page(page, 0) == ["Sur un"]
    assert asked["asked"] == []

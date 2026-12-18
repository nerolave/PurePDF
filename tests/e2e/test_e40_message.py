"""Step 40, points 8 to 11: the page says when the capped history dropped its oldest steps.

The cap of the engine is lowered by monkeypatch of app.engine.document (the server of the tests
runs in this process), so every operation past the fifth drops the oldest step. The operations
are real gestures of the page (« Tourner à droite », « Annuler »).
"""

from __future__ import annotations

from playwright.sync_api import expect

from app.engine import document
from fixtures import e02_pdfs

FULL = ("L'historique d'annulation est plein\u00a0: les opérations les plus anciennes ne peuvent plus "
        "être annulées.")
OLDEST = ("Vous êtes revenu à la plus ancienne opération gardée\u00a0: les opérations plus anciennes ne "
          "peuvent plus être annulées.")


def _open(page, ui, name="e40.pdf", data=None):
    ui.open_bytes(page, name, data or e02_pdfs.words_pdf())
    ui.wait_open(page, name, 5)


def _revision(page):
    return page.evaluate("Editor.state.doc.revision")


def _rotate(page, ui):
    """One rotation of the current page by the command of the page, waited until shown."""
    before = _revision(page)
    ui.click_command(page, "Tourner à droite")
    page.wait_for_function("(r) => Editor.state.doc && Editor.state.doc.revision !== r", arg=before)


def _undo(page):
    before = _revision(page)
    page.locator("#btn-undo").click()
    page.wait_for_function("(r) => Editor.state.doc && Editor.state.doc.revision !== r", arg=before)


def _lines(page, text):
    """The lines of « Messages » that carry `text`, with the count of each (×n of a repetition)."""
    page.wait_for_timeout(100)  # the messages are written after the gesture (setTimeout 0)
    return page.evaluate("""(t) => [...document.querySelectorAll('#messages > .message')]
        .filter((l) => l.e11Text === t).map((l) => [l.classList.contains('info'), l.e11Count || 1])""", text)


def test_full_history_is_said_once_after_three_drops(page, ui, monkeypatch):
    monkeypatch.setattr(document, "HISTORY_CAP", 0)
    _open(page, ui)
    for _ in range(5):
        _rotate(page, ui)
    assert page.evaluate("Editor.state.doc.undo_dropped") == 0
    assert _lines(page, FULL) == []
    for dropped in (1, 2, 3):
        _rotate(page, ui)
        assert page.evaluate("Editor.state.doc.undo_dropped") == dropped
        expect(page.locator(".message.info").filter(has_text=FULL)).to_have_count(1)
        assert _lines(page, FULL) == [[True, 1]], dropped
    assert _lines(page, OLDEST) == []


def test_undoing_the_oldest_kept_step_says_the_older_ones_are_gone(page, ui, monkeypatch):
    monkeypatch.setattr(document, "HISTORY_CAP", 0)
    _open(page, ui)
    for _ in range(7):
        _rotate(page, ui)
    for _ in range(4):
        _undo(page)
        assert _lines(page, OLDEST) == []
    _undo(page)  # the fifth and last step kept
    expect(page.locator("#btn-undo")).to_be_disabled()
    expect(page.locator(".message.info").filter(has_text=OLDEST)).to_have_count(1)
    assert _lines(page, OLDEST) == [[True, 1]]
    assert _lines(page, FULL) == [[True, 1]]  # not said again by the undos


def test_a_document_without_drop_says_neither_message(page, ui):
    _open(page, ui)
    for _ in range(8):
        _rotate(page, ui)
    while page.evaluate("Editor.state.doc.can_undo"):
        _undo(page)
    assert page.evaluate("Editor.state.doc.undo_dropped") == 0
    assert _lines(page, FULL) == [] and _lines(page, OLDEST) == []


def test_another_document_is_told_again_once(page, ui, monkeypatch, tmp_path):
    monkeypatch.setattr(document, "HISTORY_CAP", 0)
    _open(page, ui)
    for _ in range(6):
        _rotate(page, ui)
    assert _lines(page, FULL) == [[True, 1]]
    # saved, so that opening another one asks nothing
    e02_pdfs.save_as(page, tmp_path / "premier.pdf")
    _open(page, ui, name="second.pdf", data=e02_pdfs.words_pdf(["un", "deux", "trois", "quatre", "cinq"]))
    assert page.evaluate("Editor.state.doc.undo_dropped") == 0
    for _ in range(5):
        _rotate(page, ui)
    assert _lines(page, FULL) == [[True, 1]]  # nothing new before a drop of this document
    for _ in range(2):
        _rotate(page, ui)
    assert _lines(page, FULL) == [[True, 2]]  # one more time for the second document only

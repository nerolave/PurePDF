"""« Ouvrir » another document drops a typed text of « Corriger le texte » without a question.

Defect: a word chosen with « Corriger le texte », « Nouveau » typed in « Nouveau texte », the
document without unsaved change; then « Ouvrir » in the toolbar and another PDF chosen: the other
document opens, the view of the word closes and the typed text is gone, no question asked.

Expected: the question « Abandonner le texte en cours de modification ? » is asked once before
the typed text goes (refused, the first document, the word and the typed text stay).
"""

from __future__ import annotations

import pytest

import test_e09_captures_aide as aide
from test_e10_saisie import QUESTION, TYPED, _chosen_word


class Precondition(Exception):
    """A precondition that failed: never the expected failure of the strict xfail."""


def test_ouvrir_another_document_asks_before_dropping_the_typed_text(page, ui):
    questions = []
    try:
        field = _chosen_word(page, ui, questions, accept=False)
        assert page.locator("#doc-name").inner_text() == "atelier.pdf"  # precondition: the first document is shown
    except AssertionError as error:
        raise Precondition(str(error)) from error

    ui.open_bytes(page, "autre.pdf", aide.atelier_pdf())
    page.wait_for_timeout(1500)

    kept = field.is_visible() and field.input_value() == TYPED
    assert QUESTION in questions or kept, (
        f"the typed text went without a question: questions {questions}, "
        f"document {page.locator('#doc-name').inner_text()!r}, field shown {field.is_visible()}")

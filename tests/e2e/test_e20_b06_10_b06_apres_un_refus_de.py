"""Step 20, B06 (B06 of step 10, recette 20 point 6): after a refusal of the question, the focus goes
back into the field of « Corriger le texte », the caret at the end.

Defect: a word chosen, « Nouveau » typed, then a gesture that asks « Abandonner le texte en cours
de modification ? » (a click on another task of the rail, on another word, on the thumbnail of
another page, Échap outside the field): refused, the typed text stays but the focus stays on what
was clicked (or on the page), so that the next key typed does not go into the field.

Expected: refused, the focus is in « Nouveau texte » and the caret after the last letter, so that
typing goes on where it stopped.
"""

from __future__ import annotations

import pytest
from playwright.sync_api import expect

from test_e10_saisie import QUESTION, TYPED, _chosen_word, _on_page, _rail


def _thumbnail(page):
    page.get_by_role("navigation", name="Vignettes des pages").get_by_role("button", name="Page 2", exact=True).click()


def _task(page):
    _rail(page, "Pages").click()


def _word(page):
    _on_page(page, 300, 83)


def _escape(page):
    page.locator("#btn-zoom-in").focus()
    page.keyboard.press("Escape")


GESTURES = {"vignette": _thumbnail, "rail": _task, "autre_mot": _word, "echap": _escape}


@pytest.mark.parametrize("gesture", list(GESTURES))
def test_a_refusal_gives_the_focus_back_to_the_field_caret_at_the_end(page, ui, gesture):
    questions = []
    field = _chosen_word(page, ui, questions, accept=False)
    GESTURES[gesture](page)
    page.wait_for_timeout(600)
    assert questions == [QUESTION], questions
    expect(field).to_have_value(TYPED)
    expect(field).to_be_focused()
    caret = field.evaluate("(f) => [f.selectionStart, f.selectionEnd]")
    assert caret == [len(TYPED), len(TYPED)], caret
    page.keyboard.type(" suite")
    expect(field).to_have_value(TYPED + " suite")

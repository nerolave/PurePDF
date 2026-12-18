"""A click on the thumbnail of another page drops a typed text of « Corriger le texte » without a question.

Defect: a word chosen with « Corriger le texte » on page 1, « Nouveau » typed in « Nouveau texte »,
then a click on the thumbnail « Page 2 » of the strip « Vignettes des pages » (always shown): the
page changes, the view of the word closes and the typed text is gone, no question asked.

Expected: a typed text is not dropped without the question « Abandonner le texte en cours de
modification ? »: either the page change asks it (refused, page 1, the word, its frame and the
typed text stay), or the typed text survives the page change.
"""

from __future__ import annotations

import pytest
from playwright.sync_api import expect

from test_e10_saisie import QUESTION, TYPED, _chosen_word


class Precondition(Exception):
    """A precondition that failed: never the expected failure of the strict xfail."""


def test_thumbnail_of_another_page_does_not_drop_the_typed_text_silently(page, ui):
    questions = []
    try:
        field = _chosen_word(page, ui, questions, accept=False)
        thumb = page.get_by_role("navigation", name="Vignettes des pages").get_by_role("button", name="Page 2",
                                                                                      exact=True)
        expect(thumb).to_be_visible()  # precondition: the strip shows the thumbnail of page 2
    except AssertionError as error:
        raise Precondition(str(error)) from error

    thumb.click()
    page.wait_for_timeout(800)

    kept = field.is_visible() and field.input_value() == TYPED
    assert questions == [QUESTION] or kept, (
        f"the typed text went without a question: questions {questions}, field shown {field.is_visible()}")

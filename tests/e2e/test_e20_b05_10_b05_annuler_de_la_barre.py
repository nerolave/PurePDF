"""Step 20, B05 (B05 of step 10, recette 20 point 5): « Annuler » of the bar, and Ctrl+Z outside the
field, do not drop the typed text of a second word without the question.

Defect: with « Corriger le texte », a first word replaced (the history has a step to undo), then a
second word chosen and a text typed for it: « Annuler » of the bar (or Ctrl+Z, the focus outside
the field) undoes the first replacement and drops the second word and its typed text, no question.

Expected: the question « Abandonner le texte en cours de modification ? » first; refused, nothing
is undone and the second word, its frame and its typed text stay; accepted, the word is dropped
and the first replacement undone. In the field, Ctrl+Z stays the undo of the field.
"""

from __future__ import annotations

from playwright.sync_api import expect

from bandeaux import close_banners
from test_e10_saisie import QUESTION, TYPED, _chosen_word, _on_page

SECOND = "Second"


def _second_word(page, ui, questions, accept):
    field = _chosen_word(page, ui, questions, accept=accept)
    page.keyboard.press("Enter")  # the first word replaced
    expect(page.locator(".message.success").last).to_have_text("Texte remplacé.")
    page.wait_for_function("Editor.state.doc.can_undo === true")
    close_banners(page)  # they cover the second word (step 85)
    _on_page(page, 300, 83)
    expect(field).to_be_visible()
    first = field.input_value()
    assert first not in ("", TYPED), first  # precondition: the second word is chosen
    page.keyboard.type(SECOND)
    expect(field).to_have_value(SECOND)
    return field


def _revision(page):
    return page.evaluate("Editor.state.doc.revision")


def test_annuler_of_the_bar_refused_keeps_the_second_word_and_undoes_nothing(page, ui):
    questions = []
    field = _second_word(page, ui, questions, accept=False)
    before = _revision(page)
    page.locator("#btn-undo").click()
    page.wait_for_timeout(500)
    assert questions == [QUESTION], questions
    assert _revision(page) == before
    expect(field).to_be_visible()
    expect(field).to_have_value(SECOND)
    expect(page.locator("#textedit-frame")).to_be_visible()


def test_ctrl_z_outside_the_field_refused_keeps_the_second_word(page, ui):
    questions = []
    field = _second_word(page, ui, questions, accept=False)
    before = _revision(page)
    page.locator("#btn-zoom-in").focus()
    page.keyboard.press("Control+z")
    page.wait_for_timeout(500)
    assert questions == [QUESTION], questions
    assert _revision(page) == before
    expect(field).to_have_value(SECOND)
    expect(page.locator("#textedit-frame")).to_be_visible()


def test_annuler_of_the_bar_accepted_drops_the_word_and_undoes(page, ui):
    questions = []
    field = _second_word(page, ui, questions, accept=True)
    page.locator("#btn-undo").click()
    page.wait_for_function("Editor.state.doc.can_undo === false")
    assert questions == [QUESTION], questions
    expect(field).to_be_hidden()
    expect(page.locator("#textedit-frame")).to_be_hidden()


def test_ctrl_z_in_the_field_is_the_undo_of_the_field(page, ui):
    questions = []
    field = _second_word(page, ui, questions, accept=False)
    before = _revision(page)
    expect(field).to_be_focused()
    page.keyboard.press("Control+z")
    page.wait_for_timeout(500)
    assert questions == []
    assert _revision(page) == before
    expect(field).to_be_visible()

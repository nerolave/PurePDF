"""Step 20, B04 (B04 of step 10, recette 20 point 4): Échap outside the field of « Corriger le texte »
does not drop a typed text without the question.

Defect: a word chosen, « Nouveau » typed in « Nouveau texte », the focus outside the field (on the
page, on a button of the panel): Échap drops the chosen word and the typed text, no question.

Expected: Échap outside the field asks « Abandonner le texte en cours de modification ? »; refused,
the word, its frame and the typed text stay, and the focus goes back into the field; accepted, the
word is dropped and the tool stays armed. Without a typed text, Échap drops the word at once, as
before; in the field, Échap cancels as the panel says (« Échap annule »).
"""

from __future__ import annotations

from playwright.sync_api import expect

from test_e10_saisie import QUESTION, TYPED, WORD, _chosen_word, _textedit_armed


def _outside(page):
    """The focus leaves the field for the button « Zoom avant » (outside the field and the panel)."""
    page.locator("#btn-zoom-in").focus()
    expect(page.locator("#textedit-input")).not_to_be_focused()


def test_escape_outside_the_field_refused_keeps_the_word_and_its_text(page, ui):
    questions = []
    field = _chosen_word(page, ui, questions, accept=False)
    _outside(page)
    page.keyboard.press("Escape")
    page.wait_for_timeout(400)
    assert questions == [QUESTION], questions
    expect(field).to_be_visible()
    expect(field).to_have_value(TYPED)
    expect(page.locator("#textedit-frame")).to_be_visible()
    expect(field).to_be_focused()
    assert _textedit_armed(page)


def test_escape_outside_the_field_accepted_drops_the_word(page, ui):
    questions = []
    field = _chosen_word(page, ui, questions, accept=True)
    _outside(page)
    page.keyboard.press("Escape")
    page.wait_for_timeout(400)
    assert questions == [QUESTION], questions
    expect(field).to_be_hidden()
    expect(page.locator("#textedit-frame")).to_be_hidden()
    assert _textedit_armed(page)


def test_escape_without_a_typed_text_or_in_the_field_asks_nothing(page, ui):
    questions = []
    field = _chosen_word(page, ui, questions, accept=False, typed=False)
    _outside(page)
    page.keyboard.press("Escape")
    expect(field).to_be_hidden()
    assert questions == []
    # in the field, Échap cancels the typed text, as the panel says
    box = page.locator("#page-image").bounding_box()
    page.mouse.click(box["x"] + box["width"] * 90 / 595, box["y"] + box["height"] * 83 / 842)
    # the hidden field keeps « Dossier » from the first choice: wait for the word chosen again,
    # field shown and focused, before typing (a slow lookup let the keys go elsewhere)
    expect(field).to_be_visible()
    expect(field).to_be_focused()
    expect(field).to_have_value(WORD)
    page.keyboard.type(TYPED)
    expect(field).to_have_value(TYPED)
    page.keyboard.press("Escape")
    expect(field).to_be_hidden()
    assert questions == []

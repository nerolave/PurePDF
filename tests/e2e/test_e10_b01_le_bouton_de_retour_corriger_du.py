"""The back button « Corriger » of the view drops a typed text of « Corriger le texte » without a question.

Defect: a word chosen with « Corriger le texte », « Nouveau » typed in « Nouveau texte », then a
click on the back button « Corriger » at the top of the panel (aria-label « Retour à Corriger »):
the view closes, the frame leaves the word and the typed text is gone, no question asked. This
back button is the only way, by the mouse, to reach the list of the other tools of « Corriger »
(« Modifier la ligne », « Modifier le paragraphe », « Corriger le scan ») while the word is shown,
so the guard of recette point 3 is passed by before the other tool is armed. The back button of a
modified zone of « Modifier la ligne » asks (B33).

Expected: the click asks « Abandonner le texte en cours de modification ? » once; refused, the
view, the word, its frame and the typed text stay; accepted, the list of « Corriger » comes back.
"""

from __future__ import annotations

from playwright.sync_api import expect

from test_e10_saisie import QUESTION, TYPED, _chosen_word


def test_back_button_refused_keeps_the_typed_text(page, ui):
    questions = []
    field = _chosen_word(page, ui, questions, accept=False)
    back = page.get_by_role("button", name="Retour à Corriger")
    expect(back).to_be_visible()  # precondition: the view of the chosen word shows its back button

    back.click()
    page.wait_for_timeout(500)

    assert questions == [QUESTION], f"the back button asks once before dropping the typed text, got {questions}"
    expect(field).to_be_visible()
    assert field.input_value() == TYPED
    expect(page.locator("#textedit-frame")).to_be_visible()

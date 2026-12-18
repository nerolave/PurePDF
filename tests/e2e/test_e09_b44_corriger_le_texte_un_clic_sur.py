"""Another word chosen takes the place of a chosen word whose new text was typed, without a question.

Recette 09, points 4 and 9, and the rule of B33, B34, B42 and B43: a text being typed is never
dropped without the question « Abandonner le texte en cours de modification ? ».
Path: « Corriger le texte », a click on the word « Dossier », « Nouveau » typed in the field of
the panel; a click on another word of the page (« 2026 »). The panel shows the new word, the
text typed is lost and no question is asked. Since B42 the same typed word asks the question
when the view of another tool takes the panel (a kept « Texte » block, a zone of Corriger);
a click of its own tool does not.

Expected: the question is asked once; refused, the first word and its typed text stay.
Note: the gesture behaved the same before step 09 (step 05).
"""

from __future__ import annotations

from playwright.sync_api import expect

import pytest
import test_e09_captures_aide as aide

QUESTION = "Abandonner le texte en cours de modification\u00a0?"


def _on_page(page, x, y):
    box = page.locator("#page-image").bounding_box()
    page.mouse.click(box["x"] + box["width"] * x / 595, box["y"] + box["height"] * y / 842)


def test_another_word_asks_before_it_replaces_a_chosen_word_with_a_typed_text(page, ui):
    questions = []

    def answer(dialog):
        questions.append(dialog.message)
        dialog.dismiss()  # « Annuler »: the typed text must stay

    page.on("dialog", answer)
    ui.open_bytes(page, "atelier.pdf", aide.atelier_pdf())
    ui.wait_open(page, "atelier.pdf", 6)
    page.wait_for_function("document.getElementById('page-image').complete")
    ui.click_command(page, "Corriger le texte")
    _on_page(page, 90, 83)
    field = page.locator("#textedit-input")
    expect(field).to_have_value("Dossier")  # precondition: the word is chosen
    page.keyboard.type("Nouveau")
    expect(field).to_have_value("Nouveau")  # precondition: a new text is typed

    _on_page(page, 300, 83)  # another word of the title
    page.wait_for_timeout(800)

    assert questions == [QUESTION] and field.input_value() == "Nouveau", (
        "a click on another word must ask before the typed text goes; "
        f"questions {questions}, field {field.input_value()!r}")

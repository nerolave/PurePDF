"""B42: focusing a kept « Texte » block drops a modified paragraph of « Corriger » without a question.

Recette 09, points 4 and 9, and step 07: a modified zone (« Modifier le paragraphe ») is
never dropped without the question « Abandonner le texte en cours de modification ? ».
Since tour 8 (B34), a « Texte » block whose view ended by « Retour à Ajouter » is kept on
the page, and a focus in that block shows its formatting view again (overlay.js,
showTextView on focusin). That new view ended the view of the zone being modified, which
closed the zone (onBack, onCancel, closeZone): the text typed in the paragraph was lost.

Expected, by the same guard as the rail: the question is asked once; refused, the zone and
its text stay and the block does not take the panel; accepted, the zone closes and the block
shows its formatting. The same rule holds for a new word typed in the view of a chosen word
(« Corriger le texte »), which the same gesture also ended without a question.

Step 21 (recette 21, point 4): a case of « Texte » shows only in « Ajouter » or with « Texte »
armed. In « Corriger » the kept case is hidden and cannot be clicked: the zone, the word and
the case all stay, without a question. Both answers of the old question are kept as
parameters and now check that rule.
"""

from __future__ import annotations

import pytest
from playwright.sync_api import expect

import test_e09_captures_aide as aide

TEXT = "Bonjour saisie"
QUESTION = "Abandonner le texte en cours de modification\u00a0?"


def _on_page(page, x, y):
    box = page.locator("#page-image").bounding_box()
    page.mouse.click(box["x"] + box["width"] * x / 595, box["y"] + box["height"] * y / 842)


def _kept_text_block(page, ui, answers):
    """Open atelier.pdf, type a text block and keep it by « Retour à Ajouter »."""
    questions = []

    def answer(dialog):
        questions.append(dialog.message)
        if answers.pop(0) if answers else False:
            dialog.accept()
        else:
            dialog.dismiss()

    page.on("dialog", answer)
    ui.open_bytes(page, "atelier.pdf", aide.atelier_pdf())
    ui.wait_open(page, "atelier.pdf", 6)
    page.wait_for_function("document.getElementById('page-image').complete")
    ui.click_command(page, "Texte")
    _on_page(page, 300, 500)
    area = page.locator(".e03-block .e27-input")
    expect(area).to_be_visible()
    page.keyboard.type(TEXT)
    page.locator("#panel-slot").get_by_role("button", name="Retour à Ajouter", exact=True).click()
    page.wait_for_timeout(300)
    expect(area).to_have_js_property("value", TEXT)  # precondition: the block is kept with its text
    expect(page.locator("#panel-slot")).to_be_hidden()
    return area, questions


def _back_name(page):
    back = page.locator("#panel-slot .ph .back")
    return back.get_attribute("aria-label") if page.locator("#panel-slot").is_visible() else None


@pytest.mark.parametrize("accept", [False, True], ids=["refused", "accepted"])
def test_focus_in_a_kept_text_block_asks_before_dropping_a_modified_paragraph(page, ui, accept):
    area, questions = _kept_text_block(page, ui, [accept])

    # a paragraph of « Corriger » opened and modified
    ui.click_command(page, "Modifier le paragraphe")
    _on_page(page, 200, 150)
    zone = page.locator(".e07-zone")
    expect(zone).to_be_visible()
    zone.click()
    page.keyboard.press("End")
    page.keyboard.type(" AJOUT")
    expect(zone).to_contain_text("AJOUT")  # precondition: a modified zone
    expect(area).to_have_js_property("value", TEXT)        # the kept block is still on the page
    assert _back_name(page) == "Retour à Corriger"
    asked_before = len(questions)

    # Step 21 (recette 21, point 4): outside « Ajouter », with « Texte » not armed, the case is
    # hidden, so no click can reach it and steal the panel; the zone and the case both stay.
    expect(area).to_be_hidden()
    page.wait_for_timeout(300)
    assert questions[asked_before:] == [], questions[asked_before:]
    expect(page.locator(".e07-zone")).to_have_count(1)
    expect(page.locator(".e07-zone")).to_contain_text("AJOUT")
    assert _back_name(page) == "Retour à Corriger", "the zone keeps the panel"
    expect(area).to_have_js_property("value", TEXT)


@pytest.mark.parametrize("accept", [False, True], ids=["refused", "accepted"])
def test_focus_in_a_kept_text_block_asks_before_dropping_a_new_chosen_word(page, ui, accept):
    area, questions = _kept_text_block(page, ui, [accept])

    ui.click_command(page, "Corriger le texte")
    page.wait_for_timeout(300)
    _on_page(page, 90, 83)
    page.wait_for_selector("#panel-slot .ph .back")
    word = page.locator("#panel-slot input").first
    expect(word).to_be_visible()
    old = word.input_value()
    word.fill(old + "XYZ")  # precondition: a new word typed
    assert _back_name(page) == "Retour à Corriger"
    asked_before = len(questions)

    # Step 21: the case is hidden outside « Ajouter »; the chosen word keeps the panel and its
    # new word, the case keeps its text, nothing is asked.
    expect(area).to_be_hidden()
    page.wait_for_timeout(300)
    assert questions[asked_before:] == [], questions[asked_before:]
    assert _back_name(page) == "Retour à Corriger", "the chosen word keeps the panel"
    expect(page.locator("#panel-slot input").first).to_have_value(old + "XYZ")
    expect(area).to_have_js_property("value", TEXT)

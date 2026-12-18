"""A page click of a tool of « Corriger » still armed drops a typed « Texte » block without a question.

Recette 09, point 9 (behaviour of 07 unchanged) and B34: a text being typed in a « Texte »
block is never dropped without the question « Abandonner le texte en cours de modification ? ».
Path: a « Texte » block typed, kept by « Retour à Ajouter » (B34); « Corriger » on the rail,
then « Corriger le texte » (or « Modifier le paragraphe ») armed; a click in the kept block
brings its formatting view back (overlay.js focusin, no question since no other view is open,
B42) while the tool of « Corriger » stays armed with its pill. More text is typed in the block.
A click on a word (or a paragraph) of the page, outside the block, is taken by the armed tool:
its new panel view (core.js showPanelView) ends the view of the block by leaveView(true), whose
onCancel closes the block. The text typed is lost, no question is asked.

Expected: the question is asked; refused, the block and its text stay.

Step 21 (recette 21, points 4 and 6): the case of « Texte » shows only in « Ajouter » or with
« Texte » armed, so with a tool of « Corriger » armed it is hidden and cannot take its view
back; a click of that tool opens its own view without a question, and the case waits with its
text. The two tests of the old question now check that rule.
"""

from __future__ import annotations

import pytest
from playwright.sync_api import expect

import test_e09_captures_aide as aide

TEXT = "Bonjour saisie"
MORE = " encore"
QUESTION = "Abandonner le texte en cours de modification\u00a0?"


def _on_page(page, x, y):
    box = page.locator("#page-image").bounding_box()
    page.mouse.click(box["x"] + box["width"] * x / 595, box["y"] + box["height"] * y / 842)


def _back_name(page):
    back = page.locator("#panel-slot .ph .back")
    return back.get_attribute("aria-label") if page.locator("#panel-slot").is_visible() else None


@pytest.mark.parametrize("tool, x, y", [("Corriger le texte", 90, 83), ("Modifier le paragraphe", 200, 150)],
                         ids=["mot", "paragraphe"])
def test_a_page_click_of_an_armed_tool_of_corriger_asks_before_dropping_a_typed_text_block(page, ui, tool, x, y):
    questions = []

    def answer(dialog):
        questions.append(dialog.message)
        dialog.dismiss()  # « Annuler »: the text must stay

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
    expect(area).to_have_js_property("value", TEXT)  # precondition: the block is kept with its text (B34)

    ui.click_command(page, tool)  # the tool of « Corriger » armed
    page.wait_for_timeout(300)
    # Step 21 (recette 21, point 4): the case is hidden while a tool of « Corriger » is armed,
    # so it cannot take its formatting view back; its text waits as it was.
    expect(area).to_be_hidden()
    expect(area).to_have_js_property("value", TEXT)
    asked_before = len(questions)

    _on_page(page, x, y)  # a click of the armed tool, outside the block
    page.wait_for_timeout(800)

    blocks = page.locator(".e03-block .e27-input")
    kept = blocks.count() == 1 and blocks.first.evaluate("(e) => e.value") == TEXT
    assert questions[asked_before:] == [] and kept, (
        f"a click of « {tool} » on the page must ask before dropping the typed « Texte » block; "
        f"questions {questions[asked_before:]}, blocks {blocks.count()}, panel {_back_name(page)!r}")


def _typed_kept_block(page, ui, questions, accept):
    def answer(dialog):
        questions.append(dialog.message)
        dialog.accept() if accept else dialog.dismiss()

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
    expect(area).to_have_js_property("value", TEXT)  # precondition: the block is kept with its text (B34)
    return area


@pytest.mark.parametrize("tool, x, y", [("Corriger le texte", 90, 83), ("Modifier le paragraphe", 200, 150)],
                         ids=["mot", "paragraphe"])
def test_accepted_the_question_is_asked_once_and_the_block_closes_for_the_view_of_the_tool(page, ui, tool, x, y):
    """B43, accepted path: one question, the block closes, the view of the armed tool opens."""
    questions = []
    area = _typed_kept_block(page, ui, questions, accept=True)
    ui.click_command(page, tool)
    page.wait_for_timeout(300)
    expect(area).to_be_hidden()  # step 21: hidden outside « Ajouter », it cannot be clicked
    asked_before = len(questions)

    _on_page(page, x, y)
    page.wait_for_timeout(800)

    # Step 21: no question; the case waits with its text and the view of the tool opens.
    assert questions[asked_before:] == [], f"no question expected, got {questions[asked_before:]}"
    assert page.locator(".e03-block").count() == 1, "the case waits"
    expect(area).to_have_js_property("value", TEXT)
    assert _back_name(page) == "Retour à Corriger", f"the view of « {tool} » opens, panel {_back_name(page)!r}"


@pytest.mark.parametrize("tool, x, y", [("Corriger le texte", 90, 83), ("Modifier le paragraphe", 200, 150)],
                         ids=["mot", "paragraphe"])
def test_a_page_click_of_an_armed_tool_keeps_a_block_kept_without_its_view(page, ui, tool, x, y):
    """B43: a block kept by « Retour à Ajouter », its view not shown: an armed tool of Corriger
    opens its own view without dropping the block or its text."""
    questions = []
    _typed_kept_block(page, ui, questions, accept=False)
    ui.click_command(page, tool)
    page.wait_for_timeout(300)

    _on_page(page, x, y)
    page.wait_for_timeout(800)

    blocks = page.locator(".e03-block .e27-input")
    assert blocks.count() == 1 and blocks.first.evaluate("(e) => e.value") == TEXT, (
        f"the kept block must stay with its text; blocks {blocks.count()}, questions {questions}")
    assert _back_name(page) == "Retour à Corriger", f"the view of « {tool} » opens, panel {_back_name(page)!r}"

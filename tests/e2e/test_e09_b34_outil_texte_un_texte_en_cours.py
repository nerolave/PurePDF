"""A text being typed with « Texte » is dropped, without a question, by a click on a task of the rail.

Recette 09, points 3, 4 and 9 (the rail shows one task at a time; the block of « Texte »
has the same formatting panel as the paragraph, and its behaviour is unchanged). Before step
09 every tool was on the bar: with a text block open and typed, a click on another tool
(« Cocher », « Corriger le texte », « Signature ») left the block and its text in place
(probed on main, 2216a72). Since step 09 the other tools are reached by the rail, and a
click on any task of the rail (« Pages », just to look at its commands) removes the block:
the text typed is lost, no question, nothing written. The back button « Ajouter » of the
panel (accessible name « Retour à Ajouter ») does the same.

Expected: after the click, either a question was asked (refused here, the block stays), or
the block is still there with its text, or the text was written to the document.

Step 21 (recette 21, point 6): a change of task asks no question; the case of « Texte » stays
open with its text (shown while « Texte » stays armed). The tests of the accepted question and of the
empty block now check that rule.
"""

from __future__ import annotations

from playwright.sync_api import expect

import test_e09_captures_aide as aide

TEXT = "Bonjour saisie"


def _typed_block(page, ui):
    """« Texte », a click on the page, a text typed; gives the questions asked (all refused)."""
    questions = []

    def refuse(dialog):
        questions.append(dialog.message)
        dialog.dismiss()

    page.on("dialog", refuse)
    ui.open_bytes(page, "atelier.pdf", aide.atelier_pdf())
    ui.wait_open(page, "atelier.pdf", 6)
    page.wait_for_function("document.getElementById('page-image').complete")
    ui.click_command(page, "Texte")
    expect(page.locator("#tool-pill")).to_be_visible()
    box = page.locator("#page-image").bounding_box()
    page.mouse.click(box["x"] + box["width"] * 300 / 595, box["y"] + box["height"] * 500 / 842)
    area = page.locator(".e03-block .e27-input")
    expect(area).to_be_visible()
    page.keyboard.type(TEXT)
    expect(area).to_have_js_property("value", TEXT)  # the decor: a block whose text is typed, not yet validated
    return questions


def _text_is_safe(page, questions) -> bool:
    area = page.locator(".e03-block .e27-input")
    kept = area.count() == 1 and area.evaluate("(e) => e.value") == TEXT
    written = page.locator("#doc-modified").is_visible()
    return bool(questions) or kept or written


def test_a_click_on_a_task_of_the_rail_never_drops_a_typed_text_without_a_question(page, ui):
    questions = _typed_block(page, ui)

    page.get_by_role("navigation", name="Tâches").get_by_role("button", name="Pages", exact=True).click()
    page.wait_for_timeout(600)

    assert _text_is_safe(page, questions), (
        "a click on the task « Pages » of the rail removed the text block being typed: "
        "the text is lost, no question asked, nothing written")


def test_the_back_button_ajouter_never_drops_a_typed_text_without_a_question(page, ui):
    questions = _typed_block(page, ui)
    back = page.locator("#panel-slot").get_by_role("button", name="Retour à Ajouter", exact=True)
    expect(back).to_be_visible()

    back.click()
    page.wait_for_timeout(600)

    assert _text_is_safe(page, questions), (
        "the back button « Ajouter » removed the text block being typed: "
        "the text is lost, no question asked, nothing written")


def _open_text_block(page, ui):
    ui.open_bytes(page, "atelier.pdf", aide.atelier_pdf())
    ui.wait_open(page, "atelier.pdf", 6)
    page.wait_for_function("document.getElementById('page-image').complete")
    ui.click_command(page, "Texte")
    box = page.locator("#page-image").bounding_box()
    page.mouse.click(box["x"] + box["width"] * 300 / 595, box["y"] + box["height"] * 500 / 842)
    expect(page.locator(".e03-block .e27-input")).to_be_visible()


def test_the_question_accepted_closes_the_block_and_the_task_opens(page, ui):
    """Accepted, the question (asked once) closes the block, nothing written, and the task opens."""
    asked = []

    def accept(dialog):
        asked.append(dialog.message)
        dialog.accept()

    page.on("dialog", accept)
    _open_text_block(page, ui)
    page.keyboard.type(TEXT)
    pages = page.get_by_role("navigation", name="Tâches").get_by_role("button", name="Pages", exact=True)

    pages.click()
    page.wait_for_timeout(300)
    # Step 21 (recette 21, point 6): changing task asks no question any more; the case waits,
    # with its text (shown while « Texte » stays armed), and nothing is written.
    assert asked == [], asked
    expect(page.locator(".e03-block")).to_have_count(1)
    expect(page.locator(".e03-block .e27-input")).to_have_js_property("value", TEXT)
    expect(pages).to_have_attribute("aria-pressed", "true")
    expect(page.locator("#doc-modified")).to_be_hidden()


def test_back_to_the_list_of_ajouter_keeps_the_block_and_its_formatting_comes_back(page, ui):
    """The back button and the rail button « Ajouter » (the task of the tool) show the list of
    Ajouter and keep the block with its text, without a question, as the other tools of the bar
    did before step 09; a click in the block shows its formatting again, and Valider writes."""
    asked = []
    page.on("dialog", lambda d: (asked.append(d.message), d.dismiss()))
    _open_text_block(page, ui)
    page.keyboard.type(TEXT)
    area = page.locator(".e03-block .e27-input")
    formatting = page.get_by_role("toolbar", name="Mise en forme du texte")
    for leave in (lambda: page.locator("#panel-slot").get_by_role("button", name="Retour à Ajouter", exact=True),
                  lambda: page.get_by_role("navigation", name="Tâches").get_by_role("button", name="Ajouter", exact=True)):
        expect(formatting).to_be_visible()
        leave().click()
        page.wait_for_timeout(300)
        assert asked == [], asked
        expect(area).to_have_js_property("value", TEXT)
        expect(formatting).to_be_hidden()
        expect(page.locator("#side").get_by_role("button", name="Texte", exact=True)).to_be_visible()
        area.click()
    expect(formatting).to_be_visible()
    formatting.get_by_role("button", name="Valider").click()
    expect(page.locator(".e03-block")).to_have_count(0)
    expect(page.locator("#doc-modified")).to_be_visible()  # the text written


def test_an_empty_block_goes_without_a_question(page, ui):
    """A block where nothing was typed is closed by the rail without a question, as before."""
    asked = []

    def refuse(dialog):
        asked.append(dialog.message)
        dialog.dismiss()

    page.on("dialog", refuse)
    _open_text_block(page, ui)

    page.get_by_role("navigation", name="Tâches").get_by_role("button", name="Pages", exact=True).click()
    page.wait_for_timeout(300)
    assert asked == [], asked
    # Step 21: the case is no longer closed by a change of task; it waits, and an empty case
    # goes without a question at saving, closing and opening.
    expect(page.locator(".e03-block")).to_have_count(1)

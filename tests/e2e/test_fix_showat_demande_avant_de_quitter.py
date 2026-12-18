"""Fix of 2026-11-29 (review of the page, finding 3): Editor.showAt changed the current page without
the guards a thumbnail click respects.

Defect: a word chosen with « Corriger le texte », a new text typed, then Pg Suiv (the focus on
« Remplacer ») or a click on a bookmark of another page: the page changed, the view of the word
closed and the typed text was gone, without the question « Abandonner le texte en cours de
modification ? ».

Expected: the question is asked once; refused, the page, the view and the typed text stay; accepted,
the page changes. Without a typed text nothing is asked, and a showAt on the current page only
scrolls.
"""

from __future__ import annotations

import re

from playwright.sync_api import expect

from fixtures import e38_pdfs
from test_e10_saisie import QUESTION, TYPED, _chosen_word


def _settle(page):
    page.wait_for_timeout(700)


def _replace_button(page):
    button = page.locator("#panel-slot").get_by_role("button", name="Remplacer", exact=True)
    expect(button).to_be_visible()
    return button


def _word_of_the_corpus(page, ui, folder, questions, *, accept):
    """liens.pdf (bookmarks) open, the pane on « Signets », the word « Page » of page 1 chosen and
    « Nouveau » typed in its field."""

    def answer(dialog):
        questions.append(dialog.message)
        dialog.accept() if accept else dialog.dismiss()

    page.on("dialog", answer)
    path = e38_pdfs.liens_pdf(folder)
    page.evaluate("p => Editor._openPath(p)", str(path))
    ui.wait_open(page, "liens.pdf", e38_pdfs.PAGES)
    # step 67: a PDF opens on « Pages », the user chooses « Signets »
    page.get_by_role("tablist", name="Volet de navigation").get_by_role("tab", name="Signets", exact=True).click()
    page.wait_for_function("document.getElementById('page-image').complete")
    expect(page.locator("#e38-marks .e38-go").first).to_be_visible()
    ui.click_command(page, "Corriger le texte")
    box = page.locator("#page-image").bounding_box()
    page.mouse.click(box["x"] + box["width"] * 80 / e38_pdfs.W, box["y"] + box["height"] * 292 / e38_pdfs.H)
    field = page.locator("#textedit-input")
    expect(field).to_have_value("Page")  # precondition: the word is chosen
    page.keyboard.type(TYPED)
    expect(field).to_have_value(TYPED)  # precondition: a new text is typed
    assert questions == [], f"precondition: no question yet, got {questions}"
    return field


def _bookmark(page, title):
    return page.locator("#e38-marks .e38-go").filter(has_text=re.compile("^" + re.escape(title) + "$"))


def test_pg_suiv_refused_keeps_the_page_the_word_and_its_text(page, ui):
    questions = []
    field = _chosen_word(page, ui, questions, accept=False)
    _replace_button(page).focus()
    top = page.evaluate("document.getElementById('viewer').scrollTop")

    page.keyboard.press("PageDown")
    _settle(page)

    assert questions == [QUESTION], questions
    assert page.evaluate("Editor.state.page") == 0
    assert field.is_visible() and field.input_value() == TYPED
    assert page.evaluate("document.getElementById('viewer').scrollTop") == top, "refused, the view does not move"


def test_pg_suiv_accepted_goes_to_the_next_page(page, ui):
    questions = []
    _chosen_word(page, ui, questions, accept=True)
    _replace_button(page).focus()

    page.keyboard.press("PageDown")
    page.wait_for_function("Editor.state.page === 1")
    _settle(page)

    assert questions == [QUESTION], questions


def test_pg_suiv_without_a_typed_text_asks_nothing(page, ui):
    questions = []
    _chosen_word(page, ui, questions, accept=False, typed=False)
    _replace_button(page).focus()

    page.keyboard.press("PageDown")
    page.wait_for_function("Editor.state.page === 1")
    _settle(page)

    assert questions == [], questions


def test_a_bookmark_refused_keeps_the_page_the_word_and_its_text(page, ui, tmp_path):
    questions = []
    field = _word_of_the_corpus(page, ui, tmp_path, questions, accept=False)
    top = page.evaluate("document.getElementById('viewer').scrollTop")

    _bookmark(page, "Contexte").click()
    _settle(page)

    assert questions == [QUESTION], questions
    assert page.evaluate("Editor.state.page") == 0
    assert field.is_visible() and field.input_value() == TYPED
    assert page.evaluate("document.getElementById('viewer').scrollTop") == top, "refused, the view does not move"


def test_a_bookmark_accepted_shows_its_page(page, ui, tmp_path):
    questions = []
    _word_of_the_corpus(page, ui, tmp_path, questions, accept=True)

    _bookmark(page, "Contexte").click()
    page.wait_for_function("Editor.state.page === 1")
    _settle(page)

    assert questions == [QUESTION], questions


def test_show_at_on_the_current_page_scrolls_without_a_question(page, ui):
    questions = []
    field = _chosen_word(page, ui, questions, accept=False)

    page.evaluate("Editor.showAt(0, 120, null)")
    _settle(page)

    assert questions == [], questions
    assert page.evaluate("document.getElementById('viewer').scrollTop") == 120
    assert page.evaluate("Editor.state.page") == 0
    assert field.is_visible() and field.input_value() == TYPED

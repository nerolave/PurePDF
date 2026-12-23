"""Addition of 2026-11-29 (ergonomics review of the owner): go to a page by its number, from the
counter « Page n / N » of the zoom bar.

Expected: a click on the counter, or the focus brought to it by Tab, opens a field with the number
of the page shown; a number then Entrée shows that page, its top at the top of the view, after the
same question as a click on a thumbnail when an input is in progress; Échap closes the field
without moving; a number that is no page of the document puts the number shown back. Outside the
field the counter keeps its id and its text « Page n / N ».
"""

from __future__ import annotations

import pymupdf
import pytest
from playwright.sync_api import expect

from test_e10_saisie import QUESTION, TYPED, _chosen_word

PAGES = 6


def _pdf() -> bytes:
    doc = pymupdf.open()
    for n in range(PAGES):
        doc.new_page(width=595, height=842).insert_text((60, 90), f"Page {n + 1}", fontsize=22)
    data = doc.tobytes()
    doc.close()
    return data


def _open(page, ui):
    ui.open_bytes(page, "six.pdf", _pdf())
    ui.wait_open(page, "six.pdf", PAGES)
    expect(page.locator("#zoom-where")).to_have_text("Page 1 / 6")


def _field(page):
    return page.get_by_role("textbox", name="Numéro de la page à afficher", exact=True)


def _editing(page):
    field = _field(page)
    expect(field).to_be_visible()
    expect(field).to_be_focused()
    return field


def test_the_counter_is_named_and_keeps_its_text(page, ui):
    _open(page, ui)
    counter = page.locator("#zoom-pill").get_by_role("button", name="Aller à une page", exact=True)
    expect(counter).to_be_visible()
    assert counter.get_attribute("id") == "zoom-where"
    expect(page.locator("#zoom-page")).to_have_text("1")
    expect(page.locator("#zoom-pages")).to_have_text("6")
    expect(_field(page)).to_have_count(0)  # the field shows only while a number is typed


def test_a_click_a_number_and_enter_show_that_page(page, ui):
    _open(page, ui)
    # where a click on the thumbnail of page 4 brings the view
    page.locator("#thumbnails .thumb").nth(3).click()
    want = page.evaluate("document.getElementById('viewer').scrollTop")
    page.locator("#thumbnails .thumb").nth(0).click()

    page.locator("#zoom-where").click()
    field = _editing(page)
    expect(field).to_have_value("1")
    page.keyboard.type("4")
    page.keyboard.press("Enter")

    page.wait_for_function("Editor.state.page === 3")
    assert page.evaluate("document.getElementById('viewer').scrollTop") == want
    expect(page.locator("#zoom-where")).to_have_text("Page 4 / 6")
    expect(page.locator("#zoom-goto")).to_be_hidden()
    expect(page.locator("#page-image")).to_have_attribute("data-page", "3")
    # the keys of the pages work at once: the focus is on the page
    assert page.evaluate("document.activeElement.id") == "viewer"


def test_the_focus_by_tab_opens_the_field_and_tab_leaves_it(page, ui):
    _open(page, ui)
    # the counter ends the bar since step 95 (mock-up validated on 2026-12-22), after the eye
    page.locator("#btn-aides").focus()

    page.keyboard.press("Tab")
    field = _editing(page)
    expect(field).to_have_value("1")

    page.keyboard.press("Tab")
    expect(page.locator("#zoom-goto")).to_be_hidden()
    assert page.evaluate("!document.getElementById('zoom-where').contains(document.activeElement)")
    expect(page.locator("#zoom-where")).to_have_text("Page 1 / 6")
    assert page.evaluate("Editor.state.page") == 0

    # backwards too: from the field, Maj+Tab goes back to the button before it
    page.locator("#zoom-where").focus()
    _editing(page)
    page.keyboard.type("3")
    page.keyboard.press("Shift+Tab")
    assert page.evaluate("document.activeElement.id") == "btn-aides"
    expect(page.locator("#zoom-where")).to_have_text("Page 1 / 6")
    assert page.evaluate("Editor.state.page") == 0, "a number left without Entrée moves nothing"


def test_escape_closes_the_field_without_moving(page, ui):
    _open(page, ui)
    page.locator("#zoom-where").click()
    _editing(page)
    page.keyboard.type("5")

    page.keyboard.press("Escape")

    expect(page.locator("#zoom-goto")).to_be_hidden()
    expect(page.locator("#zoom-where")).to_have_text("Page 1 / 6")
    assert page.evaluate("Editor.state.page") == 0


@pytest.mark.parametrize("typed", ["0", "7", "99", "abc", "2,5", "-1", ""])
def test_a_number_that_is_no_page_puts_the_number_back(page, ui, typed):
    _open(page, ui)
    page.locator("#zoom-where").click()
    field = _editing(page)
    field.fill(typed)

    page.keyboard.press("Enter")
    page.wait_for_timeout(200)

    assert page.evaluate("Editor.state.page") == 0
    expect(field).to_have_value("1")
    page.keyboard.press("Escape")
    expect(page.locator("#zoom-where")).to_have_text("Page 1 / 6")


def test_the_page_asked_is_refused_with_a_typed_text_kept(page, ui):
    questions = []
    field = _chosen_word(page, ui, questions, accept=False)

    page.locator("#zoom-where").click()
    _editing(page)
    page.keyboard.type("3")
    page.keyboard.press("Enter")
    page.wait_for_timeout(600)

    assert questions == [QUESTION], questions
    assert page.evaluate("Editor.state.page") == 0
    assert field.is_visible() and field.input_value() == TYPED
    expect(page.locator("#zoom-where")).to_have_text("Page 1 / 6")


def test_the_page_asked_is_shown_once_the_question_is_accepted(page, ui):
    questions = []
    _chosen_word(page, ui, questions, accept=True)

    page.locator("#zoom-where").click()
    _editing(page)
    page.keyboard.type("3")
    page.keyboard.press("Enter")

    page.wait_for_function("Editor.state.page === 2")
    assert questions == [QUESTION], questions


def test_a_document_closed_while_the_field_is_open_hides_it(page, ui):
    _open(page, ui)
    page.locator("#zoom-where").click()
    _editing(page)

    page.evaluate("document.getElementById('btn-close').click()")
    page.wait_for_function("Editor.state.doc === null")

    expect(page.locator("#zoom-where")).to_be_hidden()
    ui.open_bytes(page, "six.pdf", _pdf())
    ui.wait_open(page, "six.pdf", PAGES)
    expect(page.locator("#zoom-where")).to_have_text("Page 1 / 6")
    expect(page.locator("#zoom-goto")).to_be_hidden()

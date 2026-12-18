"""Addition of 2026-11-29 (ergonomics review of the owner): Maj+click on a thumbnail selects the
pages from the current page to the clicked one.

Expected: the range is selected and the clicked page is shown; a second Maj+click starts again
from the same first page; Ctrl+click still adds or removes one page, a plain click still selects
one page; an input in progress is asked before the page changes, as for a plain click.
"""

from __future__ import annotations

import pymupdf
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
    return page.locator("#thumbnails .thumb")


def _selection(page):
    return page.evaluate("Editor.state.selection")


def _marked(page):
    return page.evaluate(
        "[...document.querySelectorAll('#thumbnails .thumb.is-sel')].map((t) => Number(t.dataset.page))")


def test_shift_click_selects_from_the_current_page_to_the_clicked_one(page, ui):
    thumbs = _open(page, ui)
    thumbs.nth(1).click()
    assert _selection(page) == [1]

    thumbs.nth(4).click(modifiers=["Shift"])

    assert _selection(page) == [1, 2, 3, 4]
    assert _marked(page) == [1, 2, 3, 4]
    assert page.evaluate("Editor.state.page") == 4
    expect(page.locator("#page-image")).to_have_attribute("data-page", "4")
    for n in (1, 2, 3, 4):
        expect(thumbs.nth(n)).to_have_attribute("aria-current", "true")
    expect(thumbs.nth(0)).to_have_attribute("aria-current", "false")


def test_shift_click_above_the_current_page_selects_upwards(page, ui):
    thumbs = _open(page, ui)
    thumbs.nth(4).click()

    thumbs.nth(2).click(modifiers=["Shift"])

    assert _selection(page) == [2, 3, 4]
    assert page.evaluate("Editor.state.page") == 2


def test_a_second_shift_click_starts_again_from_the_same_page(page, ui):
    thumbs = _open(page, ui)
    thumbs.nth(2).click()
    thumbs.nth(5).click(modifiers=["Shift"])
    assert _selection(page) == [2, 3, 4, 5]

    thumbs.nth(3).click(modifiers=["Shift"])
    assert _selection(page) == [2, 3]

    thumbs.nth(0).click(modifiers=["Shift"])
    assert _selection(page) == [0, 1, 2]


def test_shift_click_on_the_current_page_selects_it_alone(page, ui):
    thumbs = _open(page, ui)
    thumbs.nth(2).click(modifiers=["Control"])
    assert _selection(page) == [0, 2]

    thumbs.nth(2).click(modifiers=["Shift"])

    assert _selection(page) == [2]


def test_ctrl_click_and_plain_click_keep_their_gesture(page, ui):
    thumbs = _open(page, ui)
    thumbs.nth(1).click()
    thumbs.nth(3).click(modifiers=["Shift"])
    assert _selection(page) == [1, 2, 3]

    thumbs.nth(5).click(modifiers=["Control"])
    assert _selection(page) == [1, 2, 3, 5]
    thumbs.nth(2).click(modifiers=["Control"])
    assert _selection(page) == [1, 3, 5]
    # Ctrl wins over Maj: one page added, no range
    thumbs.nth(0).click(modifiers=["Control", "Shift"])
    assert _selection(page) == [0, 1, 3, 5]

    thumbs.nth(4).click()
    assert _selection(page) == [4]
    # after a plain click, the range starts from that page
    thumbs.nth(5).click(modifiers=["Shift"])
    assert _selection(page) == [4, 5]


def test_shift_click_asks_before_it_drops_a_typed_text(page, ui):
    questions = []
    field = _chosen_word(page, ui, questions, accept=False)
    thumbs = page.locator("#thumbnails .thumb")

    thumbs.nth(3).click(modifiers=["Shift"])
    page.wait_for_timeout(600)

    assert questions == [QUESTION], questions
    assert _selection(page) == [0] and page.evaluate("Editor.state.page") == 0
    assert field.is_visible() and field.input_value() == TYPED

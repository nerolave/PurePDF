"""Step 88, point 5: what is printed of the highlights and of the comments."""

from __future__ import annotations

import pymupdf
import pytest
from playwright.sync_api import expect

from fixtures.e88_pdfs import foreign_pdf
from test_e17_impression_page import COUNTER, _replay_view
from test_e88_annoter import open_lesson, pane

NOTE = (37, 99, 235)


def printed(page):
    page.evaluate("window.__prints || (" + COUNTER + ")()")
    n = page.evaluate("window.__prints.length")
    page.keyboard.press("Control+p")
    box = page.get_by_role("dialog", name="Imprimer")
    expect(box).to_be_visible()
    box.get_by_role("button", name="Imprimer", exact=True).click()
    page.wait_for_function("n => window.__prints.length > n", arg=n)
    return page.evaluate("window.__prints.at(-1)")


@pytest.fixture
def lesson(page, server, ui):
    doc = pymupdf.open("pdf", foreign_pdf())
    data = doc.tobytes()
    doc.close()
    open_lesson(page, server, data, 2)
    page.wait_for_function("Editor.annoter.items() && Editor.annoter.items().length > 0")
    ui.open_task(page, "Annoter")
    return page


def test_unchecked_the_icons_are_left_out_and_the_highlights_stay(lesson):
    page = lesson
    expect(page.locator("#annot-print")).not_to_be_checked()
    view = printed(page)
    assert "/page/0/print.png?" in view["srcs"][0]
    assert "/page/1.png?" in view["srcs"][1], "a page without a note is printed as before"
    assert view["loaded"] and "print-note" not in view["html"] and "Vu ailleurs" not in view["html"]


def test_checked_each_comment_has_its_number_and_its_text(lesson):
    page = lesson
    page.locator("#annot-print").check()
    view = printed(page)
    assert all("/print.png" not in s for s in view["srcs"])
    _replay_view(page, view["html"])
    assert page.locator("#print-view .print-note").count() == page.locator("#print-view .print-comments li").count() > 1
    doc = pymupdf.open("pdf", page.pdf())
    assert len(doc) == 3, len(doc)
    text = doc[2].get_text()
    assert "Commentaires" in text and "Vu ailleurs" in text and "Page 1, Alice" in text
    assert "1" in doc[0].get_text()
    page.evaluate("document.getElementById('print-view').remove()")
    # another document: the choice is not kept
    page.evaluate("Editor.closeDocument()")
    page.wait_for_function("!Editor.state.doc")
    expect(page.locator("#annot-print")).not_to_be_checked()


def test_the_list_that_cannot_be_read_prints_no_comment(lesson):
    page = lesson
    page.route("**/api/annoter/list*", lambda r: r.abort())
    page.evaluate("Editor.api('/api/annoter/highlight', {json: {parts: [{page: 1, boxes: [[50, 80, 60, 12, 0]]}], "
                  "revision: Editor.state.doc.revision}}).then(() => Editor.refresh())")
    page.wait_for_timeout(500)
    view = printed(page)
    assert all("/print.png?" in s for s in view["srcs"])
    assert pane(page).count() == 1

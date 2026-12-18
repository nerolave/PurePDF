"""Under the tool « Sélectionner », the mouse over the page is the text cursor (an I), as in Word.

Request of the human, 2026-11-26: « pour l'icône sélectionner, au lieu d'une croix, mets un I
majuscule, comme dans Word ». Before, the page kept the cross (crosshair) of the tools that place
something, and the I only showed over a word; between two words, or in a margin, the cross came back.
"""

from __future__ import annotations

from playwright.sync_api import expect

from fixtures import e33_pdfs as F


def cursor(page, selector: str) -> str:
    return page.locator(selector).first.evaluate("n => getComputedStyle(n).cursor")


def test_the_page_shows_the_text_cursor_under_the_select_tool(page, server):
    F.open_pdf(page, server, F.table_pdf("lined"), "tableau.pdf", 1)
    expect(page.locator("#btn-select")).to_have_attribute("aria-pressed", "true")
    expect(page.locator("#viewer")).to_have_class(__import__("re").compile(r"\bsel-on\b"))
    assert cursor(page, "#page-image") == "text"  # a margin or the space between two words
    assert cursor(page, ".sel-w") == "text"  # a word


def test_the_cross_comes_back_when_the_select_tool_is_left(page, server):
    """Another tool in use (the select button released by Échap leaves the tool off only while
    another tool is pressed): the page is no longer under « Sélectionner », its cursor is the cross."""
    F.open_pdf(page, server, F.table_pdf("lined"), "tableau.pdf", 1)
    page.evaluate("document.querySelector('#viewer').classList.remove('sel-on')")
    assert cursor(page, "#page-image") == "crosshair"

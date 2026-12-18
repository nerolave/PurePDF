"""Step 74, ergonomics: on a touch screen, the colour of a table comes back with the tool.

The menu of a table open, a tap on « Main » then on « Sélectionner »: the menu is closed, nothing has
the focus nor the mouse, and the table is still coloured. Recette 74, point 2: the colour stays
« tant que le menu est ouvert »."""

from playwright.sync_api import expect

from fixtures import e33_pdfs as F33
from fixtures import e74_pdfs as F


def test_no_colour_is_left_by_a_tap_on_another_tool(browser, server):
    context = browser.new_context(viewport={"width": 1280, "height": 900}, has_touch=True, reduced_motion="reduce")
    try:
        page = context.new_page()
        page.goto(server.page_url)
        page.wait_for_function("window.Editor && Editor.ready")
        page.evaluate("Editor.ready")
        F33.open_pdf(page, server, F.long_table(1), "stock.pdf", 1)
        tag = page.locator(".tab-tag")
        expect(tag).to_be_visible()
        tag.tap()
        expect(page.locator("#sel-menu")).to_be_visible()
        page.get_by_role("button", name="Main", exact=True).tap()
        expect(tag).to_be_hidden()
        page.locator("#btn-select").tap()
        expect(tag).to_be_visible()
        expect(page.locator("#sel-menu")).to_be_hidden()
        assert not page.evaluate("() => !!document.activeElement.closest('.tab-tag') || !!document.querySelector('.tab-tag:hover')")
        expect(page.locator(".tab-hl")).to_have_count(0, timeout=3000)
    finally:
        context.close()

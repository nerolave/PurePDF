"""Step 74, ergonomics: a second click on the icon does not close its menu.

In the mock-up, a click on the icon opens the menu and a second one closes it, as the arrow of
« Enregistrer » does in the application. Here the press closes the menu, then its click opens it again."""

from playwright.sync_api import expect

from fixtures import e33_pdfs as F33
from fixtures import e74_pdfs as F


def test_a_second_click_closes_the_menu(page, server):
    F33.open_pdf(page, server, F.long_table(1), "stock.pdf", 1)
    tag = page.locator(".tab-tag")
    expect(tag).to_be_visible()
    page.wait_for_timeout(1000)
    menu = page.locator("#sel-menu")
    tag.click(delay=80)
    expect(menu).to_be_visible()
    tag.click(delay=80)
    page.wait_for_timeout(500)
    expect(menu).to_be_hidden(timeout=2000)

"""Step 74, ergonomics: the colour of the table stays after a copy made by the mouse.

Recette 74, point 2: at rest the text is pastel; the table is coloured at the hover, and « cela reste
tant que le menu est ouvert ». After « Copier le tableau entier » chosen by the mouse, the menu is
closed and the mouse is away from the icon: the table must be back at rest, as in the mock-up."""

from playwright.sync_api import expect

from fixtures import e33_pdfs as F33
from fixtures import e74_pdfs as F


def test_the_table_is_at_rest_after_a_copy_by_the_mouse(page, server):
    F33.open_pdf(page, server, F.long_table(1), "stock.pdf", 1)
    tag = page.locator(".tab-tag")
    expect(tag).to_be_visible()
    page.mouse.move(2, 2)
    expect(page.locator(".tab-hl")).to_have_count(0)
    tag.click(delay=80)
    menu = page.locator("#sel-menu")
    expect(menu).to_be_visible()
    menu.get_by_role("menuitem", name="Copier le tableau entier").click(delay=80)
    expect(page.get_by_text("Tableau copié.").first).to_be_visible()
    expect(menu).to_be_hidden()
    page.mouse.move(2, 2)
    expect(page.locator(".tab-hl")).to_have_count(0, timeout=3000)

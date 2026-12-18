"""B06: the mouse over another icon while the menu of the first one gets ready: the menu opened on
the first table and the second one stayed coloured."""

from __future__ import annotations


import pymupdf
from playwright.sync_api import expect

from fixtures import e33_pdfs as F33
from fixtures import e74_pdfs as F


def test_the_table_of_the_menu_is_the_coloured_one(page, server):
    doc = pymupdf.open()
    one = F.new_page(doc)
    F.draw(one, [F.HEAD] + F.goods(0, 4), 100)
    F.draw(one, [F.HEAD] + F.goods(4, 4), 400)
    F.write(F.new_page(doc), 72, 100, "Une page de texte.")

    F33.open_pdf(page, server, F.done(doc), "deux.pdf", 2)
    tags = page.locator('.page-slot[data-page="0"] .tab-tag')
    expect(tags).to_have_count(2)
    page.evaluate("""() => {
      const [a, b] = document.querySelectorAll('.page-slot[data-page="0"] .tab-tag');
      a.focus(); a.click(); b.dispatchEvent(new MouseEvent('mouseenter')); }""")
    expect(page.locator("#sel-menu")).to_be_visible()
    lit = page.locator('.page-slot[data-page="0"] .tab-tag.on')
    expect(lit).to_have_count(1)
    assert lit.get_attribute("data-index") == tags.first.get_attribute("data-index")

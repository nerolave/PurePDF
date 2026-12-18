"""Step 74, ergonomics: the tile hides words of the page.

An article in two columns, a table in the right one close under its title: without room over the
table, the tile goes to its left, without a look at what is written there, and hides the end of a line
of the left column, at every zoom. Expected: the tile never covers a word of the page outside of its table."""

import pymupdf
from playwright.sync_api import expect

from fixtures import e33_pdfs as F33
from fixtures import e74_pdfs as F


def test_the_tile_hides_no_word_of_the_other_column(page, server):
    doc = pymupdf.open()
    one = F.new_page(doc)
    one.insert_textbox(pymupdf.Rect(48, 80, 291, 700), F.PROSE, fontsize=10, fontname="F0")
    F.write(one, 304, 92, "Tableau 1 : ventes de la saison", 9)
    F.draw(one, [["Ville", "Nb", "Prix"], ["Lyon", "12", "3,50"], ["Nice", "15", "4,50"], ["Brest", "9", "2,50"]],
           100, [304, 400, 460, 547])
    F33.open_pdf(page, server, F.done(doc), "article.pdf", 1)
    expect(page.locator(".tab-tag")).to_have_count(1, timeout=20000)
    hidden = page.evaluate("""() => {
      const t = document.querySelector('.tab-tag').getBoundingClientRect();
      const left = document.querySelector('.page-slot').getBoundingClientRect().left + 300 * Editor.state.zoom;
      return [...document.querySelectorAll('.sel-w')].map((w) => [w.textContent, w.getBoundingClientRect()])
        .filter(([, b]) => b.right < left && Math.min(b.right, t.right) - Math.max(b.left, t.left) > 3 &&
          Math.min(b.bottom, t.bottom) - Math.max(b.top, t.top) > 3).map(([text]) => text); }""")
    assert hidden == []

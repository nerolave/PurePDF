"""Step 74, ergonomics: over a background picture, the icon hides the header of its own table.

A page with a picture behind everything (letterhead, coloured background) and a title close over its
table: no room above, and the margins, empty of words, count as taken because the box of the
background covers them. The tile falls back on the corner of the table, on the first word of its
header and on the foot of the title. Without the background, the tile goes in the empty margin.
Expected: the icon never covers a word of the page, the margin being empty."""

import pymupdf
from playwright.sync_api import expect

from fixtures import e33_pdfs as F33
from fixtures import e74_pdfs as F


def test_the_icon_hides_no_word_over_a_background_picture(page, server):
    doc = pymupdf.open()
    one = F.new_page(doc)
    back = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 60, 84), False)
    back.set_rect(back.irect, (235, 240, 250))
    one.insert_image(one.rect, pixmap=back)
    F.write(one, 72, 125, "Tarif de décembre", 14)
    F.draw(one, [F.HEAD] + F.goods(0, 4), 130)
    F33.open_pdf(page, server, F.done(doc), "fond.pdf", 1)
    expect(page.locator(".tab-tag")).to_have_count(1, timeout=20000)
    expect(page.locator(".sel-w").filter(has_text="Référence")).to_have_count(1)
    hidden = page.evaluate("""() => {
      const t = document.querySelector('.tab-tag').getBoundingClientRect();
      return [...document.querySelectorAll('.sel-w')].filter((w) => {
        const b = w.getBoundingClientRect();
        return Math.min(b.right, t.right) - Math.max(b.left, t.left) > 3 &&
          Math.min(b.bottom, t.bottom) - Math.max(b.top, t.top) > 6; }).map((w) => w.textContent.trim()); }""")
    assert hidden == []

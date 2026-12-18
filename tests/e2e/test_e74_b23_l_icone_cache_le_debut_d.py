"""Step 74, ergonomics: the icon hides the title that stands close over its table.

The box of a big title goes a little under the top edge of the table (the room of its descenders):
past 2 points the icon does not count it, takes the place as empty, and covers the first letters.
Expected: the icon never covers a word of the page outside of its table."""

import pymupdf
from playwright.sync_api import expect

from fixtures import e33_pdfs as F33
from fixtures import e74_pdfs as F


def test_the_icon_hides_no_title_close_over_the_table(page, server):
    doc = pymupdf.open()
    one = F.new_page(doc)
    F.write(one, 72, 127, "Grand tarif", 24)
    F.draw(one, [F.HEAD] + F.goods(0, 4), 130)
    F33.open_pdf(page, server, F.done(doc), "titre.pdf", 1)
    expect(page.locator(".tab-tag")).to_have_count(1, timeout=20000)
    title = page.locator(".sel-w").filter(has_text="Grand")
    expect(title).to_have_count(1)
    hidden = page.evaluate("""() => {
      const t = document.querySelector('.tab-tag').getBoundingClientRect();
      return [...document.querySelectorAll('.sel-w')].filter((w) => /Grand|tarif/.test(w.textContent)).filter((w) => {
        const b = w.getBoundingClientRect();
        return Math.min(b.right, t.right) - Math.max(b.left, t.left) > 3 &&
          Math.min(b.bottom, t.bottom) - Math.max(b.top, t.top) > 6; }).map((w) => w.textContent); }""")
    assert hidden == []

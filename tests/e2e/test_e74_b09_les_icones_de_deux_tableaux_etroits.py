"""Step 74, ergonomics: the icons of two narrow tables side by side are drawn one over the other.

Recette 74, point 1: « la tuile reste seule quand la place manque ». Beside another table, the place
taken by the icon of that one is not counted: its tile covers the word « Tableau » of the first.
Expected: the icons of a page never overlap."""

import pymupdf
from playwright.sync_api import expect

from fixtures import e33_pdfs as F33
from fixtures import e74_pdfs as F


def test_the_icons_of_two_tables_side_by_side_do_not_overlap(page, server):
    doc = pymupdf.open()
    one = F.new_page(doc)
    rows = [["An", "Nb"], ["1", "12"], ["2", "15"]]
    F.draw(one, rows, 120, [72, 107, 142])
    F.draw(one, rows, 120, [150, 185, 220])
    F33.open_pdf(page, server, F.done(doc), "voisins.pdf", 1)
    tags = page.locator(".tab-tag")
    expect(tags).to_have_count(2, timeout=20000)
    a, b = sorted((tags.nth(i).bounding_box() for i in range(2)), key=lambda r: r["x"])
    over = a["x"] + a["width"] - b["x"]
    high = min(a["y"] + a["height"], b["y"] + b["height"]) - max(a["y"], b["y"])
    assert over <= 0 or high <= 0, f"the first icon goes {over:.0f} px under the second one"

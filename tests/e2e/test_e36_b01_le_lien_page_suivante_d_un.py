"""Step 36, B01: the link « Page suivante » (or « Page précédente ») of a PDF goes by a row.

The named actions NextPage and PrevPage of a link (liens.js) went to the current page plus or minus
one: with two pages side by side, « Page suivante » clicked on the left page stayed in its row,
and « Page précédente » clicked on the right page too. Wanted: the next or the previous row at the
top of the view, its first page current; with one page per row, one page. FirstPage and LastPage
stay right.
"""

from __future__ import annotations

import pymupdf
from playwright.sync_api import expect

from test_e36_deux_pages import ORDINARY, current, layout, open_doc, side_by_side, slot_box, two_pages

W, H = 595, 842
NEXT, PREV, FIRST, LAST = 0, 1, 2, 3       # data-id of the zone of each link on every page
_ACTIONS = ["NextPage", "PrevPage", "FirstPage", "LastPage"]


def links_pdf(count: int = 9) -> bytes:
    doc = pymupdf.open()
    for n in range(count):
        p = doc.new_page(width=W, height=H)
        p.insert_text((60, 80), f"Page {n + 1}", fontsize=28)
    for n in range(count):
        annots = []
        for k, action in enumerate(_ACTIONS):
            x0 = 60 + 120 * k
            x = doc.get_new_xref()
            doc.update_object(x, "<< /Type /Annot /Subtype /Link /Rect [%d 700 %d 740] /Border [0 0 0] "
                                 "/A << /S /Named /N /%s >> >>" % (x0, x0 + 100, action))
            annots.append(f"{x} 0 R")
        doc.xref_set_key(doc[n].xref, "Annots", "[" + " ".join(annots) + "]")
    data = doc.tobytes()
    doc.close()
    return data


def click_link(page, on: int, which: int) -> None:
    z = page.locator(f'.page-slot[data-page="{on}"] .e38-zone[data-id="{which}"]')
    expect(z).to_have_count(1)
    z.scroll_into_view_if_needed()
    box = z.bounding_box()
    x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
    page.mouse.move(x, y)
    page.mouse.click(x, y)


def at_top(page, n: int) -> None:
    """Page n current, the top of its row at the top of the view."""
    page.wait_for_function("(n) => Editor.state.page === n", arg=n)
    page.wait_for_timeout(250)
    assert current(page) == n
    lay = layout(page)
    assert abs(slot_box(page, n)["y"] - (lay["top"] + lay["padTop"])) <= 2, (n, slot_box(page, n), lay["top"])


def test_page_suivante_and_page_precedente_go_by_a_row_of_two_pages(page, ui):
    open_doc(page, ui, links_pdf(), "liens36.pdf", 9)
    two_pages(page)
    assert side_by_side(page, 0, 1) and side_by_side(page, 2, 3)
    click_link(page, 0, NEXT)            # on the left page of the first row
    at_top(page, 2)
    click_link(page, 3, PREV)            # on the right page of the second row
    at_top(page, 0)
    click_link(page, 1, NEXT)            # on the right page of the first row
    at_top(page, 2)
    click_link(page, 2, LAST)
    page.wait_for_function("Editor.state.page === 8")
    click_link(page, 8, FIRST)
    at_top(page, 0)


def test_one_page_per_row_goes_by_one_page(page, ui):
    open_doc(page, ui, links_pdf(5), "liens36.pdf", 5, viewport=ORDINARY)
    click_link(page, 0, NEXT)
    at_top(page, 1)
    click_link(page, 1, NEXT)
    at_top(page, 2)
    click_link(page, 2, PREV)
    at_top(page, 1)

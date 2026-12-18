"""Step 36, B03: Pg Suiv does nothing right after a click on « Deux pages côte à côte ».

Recette point 6: Page suivante and Page précédente (the keys Pg Suiv and Pg Préc) go by a row.
The defect: the keys were read only when the focus was on the page area or the body
(deuxpages.js). After a click on the button of the zoom pill, the focus stays on that button:
Pg Suiv neither changed the current page nor scrolled the page area; the same after « Ouvrir »
(focus on #btn-open). The user had first to click in the page area for the keys to work.

Wanted: Pg Suiv and Pg Préc act on the pages whatever the target of the keyboard (a button of the
bar included), except an input (field, text area, list, editable content, Editor.inputPending()),
an open dialog, and an element inside a container that scrolls itself outside #viewer (the
thumbnails, the panel, the navigation pane), where the browser keeps its own scroll.
"""

from __future__ import annotations

from test_e36_deux_pages import a4_pdf, check_rows, current, layout, open_doc, settle, two_pages


def press(page, key: str) -> None:
    page.keyboard.press(key)
    settle(page)
    page.wait_for_timeout(300)


def test_pg_suiv_goes_to_the_next_row_with_the_focus_on_the_button_two_pages(page, ui):
    open_doc(page, ui, a4_pdf(9), "neuf.pdf", 9)
    two_pages(page)
    # preconditions, read apart: two pages per row, page 1 current at the top, focus on the button
    rows = check_rows(page)
    assert [s["page"] for s in rows[0]] == [0, 1] and [s["page"] for s in rows[1]] == [2, 3]
    assert current(page) == 0
    assert page.evaluate("document.activeElement.id") == "btn-two-pages"
    top = layout(page)["scrollTop"]
    press(page, "PageDown")
    assert current(page) == 2, (
        f"Pg Suiv after « Deux pages côte à côte »: current page {current(page) + 1}, "
        f"scrollTop {top} -> {layout(page)['scrollTop']}, expected page 3 (the next row)")
    press(page, "PageDown")
    assert current(page) == 4
    assert page.evaluate("document.activeElement.id") == "btn-two-pages"
    press(page, "PageUp")
    assert current(page) == 2, f"Pg Préc with the focus on the button: page {current(page) + 1}, expected 3"


def test_pg_suiv_acts_with_the_focus_on_open_and_not_in_the_thumbnails(page, ui):
    open_doc(page, ui, a4_pdf(9), "neuf.pdf", 9)
    two_pages(page)
    assert current(page) == 0
    # the focus on « Ouvrir », as after opening a file
    page.locator("#btn-open").focus()
    assert page.evaluate("document.activeElement.id") == "btn-open"
    press(page, "PageDown")
    assert current(page) == 2, f"Pg Suiv with the focus on « Ouvrir »: page {current(page) + 1}, expected 3"
    press(page, "PageUp")
    assert current(page) == 0
    # in the thumbnails, a container that scrolls itself, the browser keeps its scroll: the pages stay
    page.locator('.thumb[data-page="0"]').focus()
    assert page.evaluate("!!document.activeElement.closest('#thumbnails')")
    top = layout(page)["scrollTop"]
    press(page, "PageDown")
    assert current(page) == 0 and layout(page)["scrollTop"] == top, (
        f"Pg Suiv in the thumbnails moved the pages: page {current(page) + 1}")

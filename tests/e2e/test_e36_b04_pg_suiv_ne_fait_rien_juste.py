"""Step 36, B04: Pg Suiv does nothing right after a command of the panel (« Tourner à gauche » of « Pages »).

Recette point 6: Page suivante and Page précédente (the keys Pg Suiv and Pg Préc) go by a row.

The defect: after a click on a command of the panel, the focus stays on that button, inside the
body of the panel (.pb, overflow-y auto). deuxpages.js gave up on any element under an ancestor
outside #viewer whose style was overflow-y auto or scroll, even when that container had nothing to
scroll (the body of « Pages »: scrollHeight equal to clientHeight). The browser then scrolled
nothing either: neither the pages nor the panel moved, and the key was lost. The same on the four
commands of « Pages ».

Wanted: the key stays with the browser only when an ancestor of the target, outside #viewer, can
still scroll in the direction of the key (Pg Suiv: content left below the visible part; Pg Préc:
content left above it); else it acts on the pages. So after « Tourner à gauche » Pg Suiv goes to
the next row and Pg Préc comes back to the row of page 1, while the thumbnails, which have room to
scroll, keep their own scroll (B03).
"""

from __future__ import annotations

from test_e36_deux_pages import a4_pdf, check_rows, current, layout, open_doc, settle, two_pages

_SCROLLER = """() => {
  for (let n = document.activeElement; n && n !== document.body; n = n.parentElement) {
    if (/^(auto|scroll)$/.test(getComputedStyle(n).overflowY))
      return {cls: String(n.className), scrollHeight: n.scrollHeight, clientHeight: n.clientHeight, scrollTop: n.scrollTop};
  }
  return null;
}"""


def press(page, key: str) -> None:
    page.keyboard.press(key)
    settle(page)
    page.wait_for_timeout(300)


def test_pg_suiv_goes_to_the_next_row_after_a_command_of_the_panel(page, ui):
    open_doc(page, ui, a4_pdf(9), "neuf.pdf", 9)
    two_pages(page)
    rows = check_rows(page)
    assert [s["page"] for s in rows[0]] == [0, 1] and [s["page"] for s in rows[1]] == [2, 3]
    ui.click_command(page, "Tourner à gauche")
    page.wait_for_function("Editor.state.doc.pages[0].rotation === 270")
    settle(page)
    # preconditions, read apart: page 1 current, the focus on the command of the panel, and the
    # container of that focus styled to scroll but with nothing to scroll
    assert current(page) == 0
    nxt = check_rows(page)[1][0]["page"]       # the first page of the next row, once the page turned
    assert page.evaluate("document.activeElement.id") == "tool-rotate-left"
    box = page.evaluate(_SCROLLER)
    assert box is not None and box["scrollHeight"] <= box["clientHeight"] + 1, box
    top = layout(page)["scrollTop"]
    press(page, "PageDown")
    assert current(page) == nxt, (
        f"Pg Suiv after « Tourner à gauche »: current page {current(page) + 1}, scrollTop of the pages "
        f"{top} -> {layout(page)['scrollTop']}, panel {box} -> {page.evaluate(_SCROLLER)}: expected page {nxt + 1}")
    assert page.evaluate("document.activeElement.id") == "tool-rotate-left"
    press(page, "PageUp")
    assert current(page) == 0, f"Pg Préc with the focus on the panel: page {current(page) + 1}, expected 1"


def test_the_thumbnails_that_can_scroll_keep_their_scroll(page, ui):
    open_doc(page, ui, a4_pdf(9), "neuf.pdf", 9)
    two_pages(page)
    assert current(page) == 0
    page.locator('.thumb[data-page="0"]').focus()
    thumbs = page.evaluate("""() => { const t = document.getElementById('thumbnails');
      return {scrollHeight: t.scrollHeight, clientHeight: t.clientHeight, scrollTop: t.scrollTop}; }""")
    # precondition, read apart: the thumbnails have content below their visible part
    assert thumbs["scrollHeight"] > thumbs["clientHeight"] + 1, thumbs
    top = layout(page)["scrollTop"]
    press(page, "PageDown")
    assert current(page) == 0 and layout(page)["scrollTop"] == top, (
        f"Pg Suiv in the thumbnails moved the pages: page {current(page) + 1}")
    assert page.evaluate("document.getElementById('thumbnails').scrollTop") > thumbs["scrollTop"], (
        "Pg Suiv in the thumbnails did not scroll them")

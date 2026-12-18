"""Step 36, B05: Pg Suiv does nothing right after a click on the switch « Tourner toutes les pages ».

Recette point 6: Page suivante and Page précédente (the keys Pg Suiv and Pg Préc) go by a row.

The defect: a click on the switch « Tourner toutes les pages » of the task « Pages » leaves the
focus on its check box (input type checkbox). deuxpages.js gave up on every INPUT, a check box
included, which has no use for Pg Suiv; the body of the panel has nothing to scroll at
1 920 x 1 080, so the browser scrolled nothing either: the key was lost.

Wanted, the rule that closes the category: the key stays with the focused element only when that
element uses Pg Suiv and Pg Préc: a TEXTAREA, a SELECT, a content editable element, an input in
progress, an INPUT of text or value (any type but checkbox, radio, button, submit, reset, image,
file, color) and a range slider. A check box, a radio button or a button give the key to the
pages (or to the container that can still scroll, rule of B04). An open dialog stays excluded.

Radio buttons: every radio of the application lives in a dialog (pages.js « PDF vers images »,
scanedit.js « Rendre le texte modifiable »), which the rule excludes anyway; none is reachable in
a panel without a dialog, so the radio case has no reading of its own here.

Apart: a text field of a panel (« Titre » of « Structure ») keeps the key.
"""

from __future__ import annotations

from test_e36_deux_pages import a4_pdf, check_rows, current, go_thumb, layout, open_doc, settle, two_pages

_SCROLLER = """() => {
  for (let n = document.activeElement; n && n !== document.body; n = n.parentElement) {
    if (/^(auto|scroll)$/.test(getComputedStyle(n).overflowY))
      return {id: n.id, scrollHeight: n.scrollHeight, clientHeight: n.clientHeight, scrollTop: n.scrollTop};
  }
  return null;
}"""


def press(page, key: str) -> None:
    page.keyboard.press(key)
    settle(page)
    page.wait_for_timeout(300)


def test_pg_suiv_goes_to_the_next_row_after_the_switch_rotate_all(page, ui):
    open_doc(page, ui, a4_pdf(9), "neuf.pdf", 9)
    two_pages(page)
    rows = check_rows(page)
    assert [s["page"] for s in rows[0]] == [0, 1] and [s["page"] for s in rows[1]] == [2, 3]
    ui.open_task(page, "Pages")
    page.locator("#side").get_by_text("Tourner toutes les pages", exact=True).click()
    settle(page)
    # preconditions, read apart: page 1 current, the focus on the check box of the switch, which
    # is ticked, no dialog open, and the panel around it with nothing to scroll
    assert current(page) == 0
    assert page.evaluate("document.activeElement.id") == "pages-rotate-all"
    assert page.evaluate("document.activeElement.type") == "checkbox"
    assert page.evaluate("document.getElementById('pages-rotate-all').checked") is True
    assert page.evaluate("document.querySelector('dialog[open]')") is None
    box = page.evaluate(_SCROLLER)
    assert box is not None and box["scrollHeight"] <= box["clientHeight"] + 1, box
    top = layout(page)["scrollTop"]
    press(page, "PageDown")
    assert current(page) == 2, (
        f"Pg Suiv after a click on « Tourner toutes les pages »: current page {current(page) + 1}, "
        f"scrollTop of the pages {top} -> {layout(page)['scrollTop']}, panel {box} -> "
        f"{page.evaluate(_SCROLLER)}: expected page 3, the first of the next row")
    press(page, "PageUp")
    assert current(page) == 0, f"Pg Préc with the focus on the switch: page {current(page) + 1}, expected 1"


def test_a_text_field_of_a_panel_keeps_the_key(page, ui):
    open_doc(page, ui, a4_pdf(9), "neuf.pdf", 9)
    two_pages(page)
    go_thumb(page, 2)
    assert current(page) == 2
    ui.open_task(page, "Structure")
    field = page.locator("#structure-title")
    field.click()
    settle(page)
    # preconditions: the focus in the text field, no dialog, and its panel already at its top, so
    # that Pg Préc has nothing to scroll there: only the rule of the text field keeps the pages still
    assert page.evaluate("document.activeElement.id") == "structure-title"
    assert page.evaluate("document.activeElement.type") == "text"
    assert page.evaluate("document.querySelector('dialog[open]')") is None
    box = page.evaluate(_SCROLLER)
    assert box is None or box["scrollTop"] == 0, box
    press(page, "PageUp")
    assert current(page) == 2, f"Pg Préc in the field « Titre »: page {current(page) + 1}, expected 3 (key kept)"
    assert page.evaluate("document.activeElement.id") == "structure-title"

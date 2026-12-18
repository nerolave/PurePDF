"""Step 46, ergonomics, tour 2: the row of the field aimed at is scrolled under the sticky head of
the panel « Formulaire », where it cannot be seen.

Recette 46, point 1: when a field takes the caret on the page, its row of the panel takes a bar, a
tint and its name in amber, and « le volet défile, s'il le faut, pour que cette ligne soit
visible ». formulaire.js scrolls the row by `row.scrollIntoView({block: "nearest"})`: when the row
lies above the visible part of the list (the human went down the page, then comes back to a field
higher up), the row is brought to the top edge of the scroller #task-body, which is the place of
the head that stays fixed there (title « Formulaire », « PAGE 1 »). The row is shown in amber
under that head, so nothing amber is seen in the panel while the page shows the field aimed at.

Expected: once a field higher up is clicked on the page, its row (its name and its control) is
the element the human sees at its place in the panel, not the head of the panel.
"""

from __future__ import annotations

import pymupdf

from fixtures import e08_formulaires_pdfs as f

PANEL = "#panel-form"

# What is seen at the middle of the name and of the control of the row of `key`: true when it
# is the row itself (or inside it), else the element that covers it.
SEEN_JS = """(key) => {
  const c = document.querySelector('#panel-form [data-key="' + key + '"]');
  const row = c.closest('.fr');
  const name = row.querySelector(':scope > .lb') || row.querySelector(':scope > span');
  const out = {};
  for (const [part, el] of [['name', name], ['control', c]]) {
    const r = el.getBoundingClientRect();
    const hit = document.elementFromPoint(r.left + Math.min(10, r.width / 2), r.top + r.height / 2);
    out[part] = hit && row.contains(hit) ? true
      : (hit ? hit.tagName + '.' + hit.className + ' « ' + hit.textContent.trim().slice(0, 30) + ' »' : null);
  }
  return out;
}"""

# The row of `key` lies above the visible part of its scroller.
ABOVE_JS = """(key) => {
  const row = document.querySelector('#panel-form [data-key="' + key + '"]').closest('.fr');
  let p = row.parentElement;
  while (p && !(p.scrollHeight > p.clientHeight && /auto|scroll/.test(getComputedStyle(p).overflowY))) p = p.parentElement;
  return row.getBoundingClientRect().bottom < p.getBoundingClientRect().top;
}"""


def _long_pdf() -> bytes:
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    for i in range(30):
        y = 30 + i * 26
        f._widget(page, pymupdf.PDF_WIDGET_TYPE_TEXT, f"ligne{i + 1:02d}", (60, y, 300, y + 20), field_value="")
    data = doc.tobytes()
    doc.close()
    return data


def _settle(page):
    page.evaluate("() => new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)))")


def test_a_row_scrolled_back_up_is_seen_and_not_hidden_under_the_head_of_the_panel(page, ui):
    page.set_viewport_size({"width": 1280, "height": 800})
    ui.open_bytes(page, "e46.pdf", _long_pdf())
    ui.wait_open(page, "e46.pdf", 1)
    page.wait_for_function("document.querySelectorAll('#form-layer [data-key]').length > 0")
    ui.open_task(page, "Formulaire")
    page.wait_for_function("document.querySelectorAll('#panel-form [data-key]').length > 0")
    layer = page.locator("#form-layer")
    first = layer.get_by_label("ligne01", exact=True)
    key = first.get_attribute("data-key")
    # the human works down the page: the panel follows to the last field
    layer.get_by_label("ligne30", exact=True).click()
    _settle(page)
    # precondition: the row of ligne01 lies above the visible part of the list
    assert page.evaluate(ABOVE_JS, key)
    # he comes back to the first field, by a click on the page
    first.click()
    _settle(page)
    assert page.evaluate("document.activeElement.getAttribute('aria-label')") == "ligne01"
    seen = page.evaluate(SEEN_JS, key)
    assert seen == {"name": True, "control": True}, (
        f"the row of the field aimed at is hidden in the panel: {seen}")

"""Fix of 2026-11-29, asked by the human: the fields of a form are on every page in sight, not on
the current page only.

Before, #form-layer carried the fields of the current page: with two pages side by side (step 36)
the page on the right showed no field until it was clicked, and a page reached by scrolling showed
its fields only once it had become the current page.

Expected: every page in sight carries its fields, each on its own page; a field of a page that is
not the current one is filled at the first click, and its page becomes the current page without
moving; a page far from the view carries none (a form of hundreds of pages stays light).
"""

from __future__ import annotations

import pymupdf

from fixtures import e08_formulaires_pdfs as f

PAGES = 8

# For each control of the layer: its page, and whether its box lies inside the slot of that page.
ON_ITS_PAGE_JS = """() => [...document.querySelectorAll('#form-layer [data-key]')].map((c) => {
  const page = Number(c.dataset.key.split(':')[0]);
  const s = document.querySelector('#viewer .page-slot[data-page="' + page + '"]').getBoundingClientRect();
  const r = c.getBoundingClientRect();
  return {page, inside: r.left >= s.left - 1 && r.right <= s.right + 1 && r.top >= s.top - 1 && r.bottom <= s.bottom + 1,
          size: [Math.round(r.width), Math.round(r.height)]};
})"""

# The pages whose slot crosses the visible part of #viewer.
IN_SIGHT_JS = """() => {
  const v = document.getElementById('viewer').getBoundingClientRect();
  return [...document.querySelectorAll('#viewer .page-slot')].filter((s) => {
    const r = s.getBoundingClientRect();
    return r.bottom > v.top && r.top < v.bottom && r.right > v.left && r.left < v.right;
  }).map((s) => Number(s.dataset.page));
}"""


def _pdf() -> bytes:
    doc = pymupdf.open()
    for n in range(PAGES):
        page = doc.new_page(width=595, height=842)
        f._widget(page, pymupdf.PDF_WIDGET_TYPE_TEXT, f"texte{n}", (200, 100, 400, 120), field_value="")
        f._widget(page, pymupdf.PDF_WIDGET_TYPE_CHECKBOX, f"case{n}", (200, 200, 215, 215), field_value=False)
    data = doc.tobytes()
    doc.close()
    return data


def _open_two_pages(page, ui):
    page.set_viewport_size({"width": 1600, "height": 900})
    ui.open_bytes(page, "fix.pdf", _pdf())
    ui.wait_open(page, "fix.pdf", PAGES)
    page.wait_for_function("document.querySelectorAll('#form-layer [data-key]').length > 0")
    if page.locator("#btn-two-pages").get_attribute("aria-pressed") != "true":
        page.locator("#btn-two-pages").click()
    page.wait_for_function(
        """() => { const s = document.querySelectorAll('#viewer .page-slot');
                   return s.length > 1 && s[0].offsetTop === s[1].offsetTop; }""")


def _layer(page, name):
    return page.locator("#form-layer").get_by_label(name, exact=True)


def test_the_two_pages_side_by_side_both_carry_their_fields(page, ui):
    _open_two_pages(page, ui)
    assert page.evaluate("Editor.state.page") == 0
    seen = page.evaluate(IN_SIGHT_JS)
    assert seen[:2] == [0, 1], seen
    page.wait_for_function(
        "document.querySelectorAll('#form-layer [data-key^=\"1:\"]').length === 2")
    controls = page.evaluate(ON_ITS_PAGE_JS)
    pages = sorted({c["page"] for c in controls})
    assert set(seen) <= set(pages), (seen, pages)
    assert all(c["inside"] for c in controls), controls
    # a page far from the view carries no control
    assert PAGES - 1 not in pages, pages


def test_a_field_of_the_page_on_the_right_is_filled_at_the_first_click(page, ui):
    _open_two_pages(page, ui)
    field = _layer(page, "texte1")
    field.wait_for(state="visible")
    top = page.evaluate("document.getElementById('viewer').scrollTop")
    field.click()
    page.keyboard.type("bonjour")
    # its page becomes the current page, where it is, and the typing is kept
    page.wait_for_function("Editor.state.page === 1")
    assert page.evaluate("document.getElementById('viewer').scrollTop") == top
    assert page.evaluate("document.activeElement.value") == "bonjour"
    page.keyboard.press("Enter")
    panel_value = """() => { const c = document.querySelector('#form-layer [data-key^="1:"]');
                             return c && c.e08Field && c.e08Field.value === 'bonjour'; }"""
    page.wait_for_function(panel_value)
    # the page on the left still carries its fields
    assert page.locator('#form-layer [data-key^="0:"]').count() == 2


def test_a_box_of_the_page_on_the_right_is_ticked_at_the_first_click(page, ui):
    _open_two_pages(page, ui)
    box = _layer(page, "case1")
    box.wait_for(state="visible")
    box.click()
    page.wait_for_function(
        """() => { const c = [...document.querySelectorAll('#form-layer [data-key^="1:"]')]
                     .find((e) => e.type === 'checkbox');
                   return c && c.checked && c.e08Field.value === true; }""")


def test_scrolling_brings_the_fields_of_the_pages_reached(page, ui):
    _open_two_pages(page, ui)
    last = PAGES - 1
    assert page.locator(f'#form-layer [data-key^="{last}:"]').count() == 0
    page.evaluate("() => { const v = document.getElementById('viewer'); v.scrollTop = v.scrollHeight; }")
    page.wait_for_function(
        f"document.querySelectorAll('#form-layer [data-key^=\"{last}:\"]').length === 2")
    controls = page.evaluate(ON_ITS_PAGE_JS)
    assert all(c["inside"] for c in controls), controls
    # the first page, far above now, carries no control any more once it is no longer the current
    # page (the scroll settled)
    page.wait_for_function("Editor.state.page !== 0")
    page.wait_for_function("document.querySelectorAll('#form-layer [data-key^=\"0:\"]').length === 0")


def test_tab_goes_from_the_last_field_of_a_page_to_the_first_of_the_next(page, ui):
    _open_two_pages(page, ui)
    _layer(page, "case0").focus()
    page.keyboard.press("Tab")
    assert page.evaluate("document.activeElement.getAttribute('aria-label')") == "texte1"


def test_a_field_of_the_page_on_the_right_aimed_at_in_the_panel_is_marked_on_its_page(page, ui):
    # the case the human showed: a click on a field of page 2 in the panel « Formulaire »
    _open_two_pages(page, ui)
    ui.open_task(page, "Formulaire")
    target = page.locator("#panel-form").get_by_label("texte1", exact=True)
    target.wait_for(state="visible")
    key = target.get_attribute("data-key")
    target.click()
    page.wait_for_function(
        """(key) => { const c = document.querySelector('#form-layer [data-key="' + key + '"]');
                      return c && c.classList.contains('e46-on'); }""", arg=key)
    # recette 46, point 2: the page shown does not change, the caret stays in the panel
    assert page.evaluate("Editor.state.page") == 0
    assert page.evaluate("document.activeElement.closest('#panel-form') !== null")

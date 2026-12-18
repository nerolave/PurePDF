"""Step 46, ergonomics, tour 2: a field aimed at from the panel is scrolled on the page under the
floating bar of the zoom, which hides its value.

Recette 46, point 2: when a field takes the caret in the panel, its twin on the page takes the amber
outline and wash « qui laisse lire la valeur », and « la page défile, s'il le faut, pour le
montrer ». formulaire.js scrolls the twin by `target.scrollIntoView({block: "nearest"})`: a field
lying below the visible part of the page is brought to the bottom edge of the scroller of the
page, which is where the floating bar of the zoom (#zoom-pill, « Page 1 / 1 », « − 300 % + »,
« Ajuster à la largeur ») lies over the page. Zoomed in, the field aimed at ends under that bar: its
value is hidden, only the ends of its outline and its tag are seen.

Expected: once the field is aimed at from the panel, the whole width of the field, at the height
of its value, is the field itself for the eye (elementFromPoint), not the bar of the zoom.
"""

from __future__ import annotations

import pymupdf

from fixtures import e08_formulaires_pdfs as f

PANEL = "#panel-form"

# What is seen along the middle line of the control of `key`, at nine points across its width:
# true where it is the control, else the element over it; with the box of the control.
SEEN_JS = """(key) => {
  const c = document.querySelector('#form-layer [data-key="' + key + '"]');
  const r = c.getBoundingClientRect();
  const y = (r.top + r.bottom) / 2;
  const seen = [];
  for (let i = 0; i < 9; i++) {
    const x = r.left + 6 + (r.width - 12) * i / 8;
    const h = document.elementFromPoint(x, y);
    seen.push(h === c || c.contains(h) ? true : (h ? h.tagName + '#' + h.id + '.' + h.className : null));
  }
  return {box: [r.left, r.top, r.right, r.bottom], seen};
}"""

# The control of `key` lies below the visible part of the scroller of the page.
BELOW_JS = """(key) => {
  const c = document.querySelector('#form-layer [data-key="' + key + '"]');
  let p = document.getElementById('viewer');
  while (p && !(p.scrollHeight > p.clientHeight && /auto|scroll/.test(getComputedStyle(p).overflowY))) p = p.parentElement;
  return c.getBoundingClientRect().top >= p.getBoundingClientRect().bottom;
}"""


def _pdf() -> bytes:
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    f._widget(page, pymupdf.PDF_WIDGET_TYPE_TEXT, "haut", (200, 40, 400, 60), field_value="")
    f._widget(page, pymupdf.PDF_WIDGET_TYPE_TEXT, "bas", (200, 800, 400, 820), field_value="")
    data = doc.tobytes()
    doc.close()
    return data


def _settle(page):
    page.evaluate("() => new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)))")


def test_a_field_aimed_at_from_the_panel_is_not_left_under_the_bar_of_the_zoom(page, ui):
    page.set_viewport_size({"width": 1280, "height": 800})
    ui.open_bytes(page, "e46.pdf", _pdf())
    ui.wait_open(page, "e46.pdf", 1)
    page.wait_for_function("document.querySelectorAll('#form-layer [data-key]').length > 0")
    ui.open_task(page, "Formulaire")
    page.wait_for_function("document.querySelectorAll('#panel-form [data-key]').length > 0")
    while page.locator("#zoom-factor").inner_text() != "300 %":
        page.locator("#btn-zoom-in").click()
    page.wait_for_function("document.getElementById('page-image').complete")
    page.wait_for_timeout(300)
    key = page.locator("#form-layer").get_by_label("bas", exact=True).get_attribute("data-key")
    # precondition: the field lies below the visible part of the page, and the bar of the zoom is shown
    assert page.evaluate(BELOW_JS, key)
    assert page.locator("#zoom-pill").is_visible()
    # the human takes the field in the panel: a click in its control
    page.locator(f'{PANEL} [data-key="{key}"]').click()
    _settle(page)
    page.wait_for_timeout(200)
    assert page.evaluate("document.activeElement.closest('#panel-form') !== null")
    got = page.evaluate(SEEN_JS, key)
    assert all(s is True for s in got["seen"]), (
        f"the field aimed at is shown under the bar of the zoom: {got}")

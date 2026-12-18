"""Fix of 2026-11-29, decided by the human (« fais défiler la page jusqu'au champ »): a field aimed
at in the panel « Formulaire » while its page is far from the view is scrolled to.

The layer of the fields carries the pages in sight only: a field of a far page had no control on the
page, so nothing was marked and nothing scrolled.

Expected: the page of the field becomes the current page, the view scrolls to the field, its control
is on the page with the mark of the field aimed at, the caret stays in the panel and what is typed
there is written in the field.
"""

from __future__ import annotations

import pymupdf

from fixtures import e08_formulaires_pdfs as f

PANEL = "#panel-form"
PAGES = 8

MARKED_IN_VIEW_JS = """(key) => {
  const c = document.querySelector('#form-layer [data-key="' + key + '"]');
  if (!c || !c.classList.contains('e46-on')) return false;
  const v = document.getElementById('viewer').getBoundingClientRect(), r = c.getBoundingClientRect();
  return r.top >= v.top - 1 && r.bottom <= v.bottom + 1;
}"""


def _pdf() -> bytes:
    doc = pymupdf.open()
    for n in range(PAGES):
        page = doc.new_page(width=595, height=842)
        f._widget(page, pymupdf.PDF_WIDGET_TYPE_TEXT, f"texte{n}", (200, 400, 400, 420), field_value="")
    data = doc.tobytes()
    doc.close()
    return data


def _open(page, ui):
    page.set_viewport_size({"width": 1280, "height": 800})
    ui.open_bytes(page, "fix.pdf", _pdf())
    ui.wait_open(page, "fix.pdf", PAGES)
    page.wait_for_function("document.querySelectorAll('#form-layer [data-key]').length > 0")
    ui.open_task(page, "Formulaire")
    page.wait_for_function(f"document.querySelectorAll('#panel-form [data-key]').length === {PAGES}")


def _panel(page, name):
    return page.locator(PANEL).get_by_label(name, exact=True)


def test_a_field_of_a_far_page_aimed_at_in_the_panel_is_scrolled_to(page, ui):
    _open(page, ui)
    far = PAGES - 1
    target = _panel(page, f"texte{far}")
    key = target.get_attribute("data-key")
    # precondition: the page of the field is far from the view, the layer has no control for it
    assert page.evaluate("Editor.state.page") == 0
    assert page.locator(f'#form-layer [data-key="{key}"]').count() == 0
    target.click()
    page.wait_for_function(f"Editor.state.page === {far}")
    page.wait_for_function(MARKED_IN_VIEW_JS, arg=key)
    # the caret stays where the human put it, and the typing goes to the field
    assert page.evaluate("document.activeElement.closest('#panel-form') !== null")
    page.keyboard.type("bonjour")
    page.keyboard.press("Enter")
    page.wait_for_function(
        """(key) => { const c = document.querySelector('#form-layer [data-key="' + key + '"]');
                      return c && c.value === 'bonjour'; }""", arg=key)
    assert page.evaluate("document.activeElement.closest('#panel-form') !== null")


def test_back_to_a_field_of_the_first_page_from_the_far_one(page, ui):
    _open(page, ui)
    far = PAGES - 1
    _panel(page, f"texte{far}").click()
    page.wait_for_function(f"Editor.state.page === {far}")
    first = _panel(page, "texte0")
    key = first.get_attribute("data-key")
    first.click()
    page.wait_for_function("Editor.state.page === 0")
    page.wait_for_function(MARKED_IN_VIEW_JS, arg=key)


def test_a_field_of_the_current_page_aimed_at_in_the_panel_changes_no_page(page, ui):
    _open(page, ui)
    top = page.evaluate("document.getElementById('viewer').scrollTop")
    _panel(page, "texte0").click()
    page.wait_for_timeout(300)
    assert page.evaluate("Editor.state.page") == 0
    assert page.evaluate("document.getElementById('viewer').scrollTop") == top

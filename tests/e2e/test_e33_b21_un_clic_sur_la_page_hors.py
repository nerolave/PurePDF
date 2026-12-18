"""Step 33, B21: a click on the page off the words no longer takes the focus from a form field,
and Ctrl+Z no longer undoes the document.

The fix of B20 made a press off the words on the page start a selection, with preventDefault on
the mousedown: the browser no longer moves the focus, so the field filled just before keeps it,
and Ctrl+Z goes to the field (its own undo) instead of the document. Shown by
test_e08_formulaire_signature_js.py::test_javascript_never_run_and_told_once_per_opened_document,
which fills « montant », presses Entrée, clicks the page image and waits for an undo of the
document that never comes.

Expected: a click on the page (off the words, or on a word) takes the focus from whatever had it
(a text field, a check box), as before the tool; Ctrl+Z then undoes the document. The drag off
the words of B20 still selects (its own test).
"""

from __future__ import annotations

import pymupdf
import pytest

from fixtures import e33_pdfs as F


def _doc() -> bytes:
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    page.insert_text((72, 300), "Une ligne de texte sous le formulaire", fontsize=16, fontname=F._arial(page))
    w = pymupdf.Widget()
    w.field_type = pymupdf.PDF_WIDGET_TYPE_TEXT
    w.field_name = "montant"
    w.field_value = ""
    w.rect = pymupdf.Rect(72, 60, 300, 80)
    page.add_widget(w)
    c = pymupdf.Widget()
    c.field_type = pymupdf.PDF_WIDGET_TYPE_CHECKBOX
    c.field_name = "accord"
    c.field_value = "Off"
    c.rect = pymupdf.Rect(72, 120, 88, 136)
    page.add_widget(c)
    return F._save(doc)


def _fill(page, kind):
    layer = page.locator("#form-layer")
    page.wait_for_function("document.querySelectorAll('#form-layer .e08f-field').length >= 2")
    if kind == "text":
        field = layer.get_by_label("montant")
        field.fill("3")
        field.press("Enter")
    else:
        field = layer.get_by_label("accord")
        field.focus()
        page.keyboard.press("Space")
    page.wait_for_function("Editor.state.doc && Editor.state.doc.can_undo")
    return field


def _point(page, where):
    """A point of the page: off every word (the white of the page), or on a word."""
    if where == "word":
        box = F.words(page).filter(has_text="ligne").first.bounding_box()
        x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
        on_word = True
    else:
        box = page.locator("#page-image").bounding_box()
        x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] * 0.8
        on_word = False
    # precondition: the point is on the page, under no field, on a word only when asked
    found = page.evaluate(
        """([x, y]) => { const v = document.getElementById('viewer'); v.classList.add('sel-hit');
             try { const el = document.elementFromPoint(x, y);
                   return { word: !!el.closest('.sel-w'), field: !!el.closest('#form-layer .e08f-field') }; }
             finally { v.classList.remove('sel-hit'); } }""", [x, y])
    assert found == {"word": on_word, "field": False}, f"the point exercises nothing: {found}"
    return x, y


@pytest.mark.parametrize("where", ["off_words", "word"])
@pytest.mark.parametrize("kind", ["text", "checkbox"])
def test_a_click_on_the_page_takes_the_focus_and_ctrl_z_undoes_the_document(page, server, kind, where):
    F.open_pdf(page, server, _doc(), "formulaire.pdf", 1)
    _fill(page, kind)
    x, y = _point(page, where)
    assert page.evaluate("document.activeElement.closest && !!document.activeElement.closest('#form-layer')"), \
        "the field has not the focus before the click: the test exercises nothing"
    page.mouse.click(x, y)
    kept = page.evaluate("!!(document.activeElement.closest && document.activeElement.closest('#form-layer'))")
    assert not kept, f"after a click on the page ({where}), the {kind} field keeps the focus"
    page.keyboard.press("Control+z")
    page.wait_for_function("!Editor.state.doc.can_undo", timeout=5000)

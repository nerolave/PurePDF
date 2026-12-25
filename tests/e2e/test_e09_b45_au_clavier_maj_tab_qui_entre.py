"""Shift+Tab through a kept « Texte » block asks « Abandonner le texte en cours de modification ? »
and the focus cannot go past the block.

Recette 09, point 16 (every control reached by the keyboard) and B42: the question belongs to a
gesture that drops a text. Path: a « Texte » block typed and kept by « Retour à Ajouter »;
« Corriger le texte », a word chosen, « Nouveau » typed in the field of the panel. Shift+Tab,
repeated from the field, walks back through the panel and the pill of the tool, then enters
the kept block: the mere arrival of the focus asks the question (overlay.js, focusin of the
block). Refused, the focus is sent back to the button it came from, and every further
Shift+Tab asks again: the thumbnails and the bar are out of reach backwards. Accepted (Enter
is the default answer of the dialog), the typed word is dropped.

Expected: walking the focus through the page asks nothing as long as no text is touched, and
the focus goes on past the block.

Step 20 (B08, recette point 8): the focus that walks through the block asks nothing (overlay.js
takes the block back on a press or a typing only). The place of the focus now names each
thumbnail (its page and its button): walked one after the other, the thumbnails all read
« thumbnails » before, so that the walk past the block looked stuck.

Step 21 (recette 21, point 4): a case of « Texte » shows only in « Ajouter » or with « Texte »
armed; in « Corriger » it is hidden and out of the walk of the focus, which reaches the
thumbnails without entering it.
"""

from __future__ import annotations

from playwright.sync_api import expect

import pytest
import test_e09_captures_aide as aide

WHERE = """() => { const a = document.activeElement;
  if (!a || a === document.body) return 'body';
  if (a.closest('.e03-block')) return 'block';
  const t = a.closest('#thumbnails [data-page]');
  if (t) return 'thumbnails:' + t.dataset.page + ':' + a.tagName + (a === t ? '' : '.' + a.className.split(' ')[0]);
  if (a.closest('#thumbnails')) return 'thumbnails';
  return a.tagName + (a.id ? '#' + a.id : '') + (typeof a.className === 'string' && a.className ? '.' + a.className.split(' ')[0] : ''); }"""


def _on_page(page, x, y):
    box = page.locator("#page-image").bounding_box()
    page.mouse.click(box["x"] + box["width"] * x / 595, box["y"] + box["height"] * y / 842)


def test_shift_tab_walks_through_a_kept_text_block_without_a_question(page, ui):
    questions = []

    def answer(dialog):
        questions.append(dialog.message)
        dialog.dismiss()  # « Annuler »: the typed word must stay

    page.on("dialog", answer)
    ui.open_bytes(page, "atelier.pdf", aide.atelier_pdf())
    ui.wait_open(page, "atelier.pdf", 6)
    page.wait_for_function("document.getElementById('page-image').complete")
    ui.click_command(page, "Texte")
    _on_page(page, 300, 500)
    area = page.locator(".e03-block .e27-input")
    expect(area).to_be_visible()
    page.keyboard.type("Bonjour saisie")
    page.locator("#panel-slot").get_by_role("button", name="Retour à Ajouter", exact=True).click()
    page.wait_for_timeout(300)
    expect(area).to_have_js_property("value", "Bonjour saisie")  # precondition: the block is kept (B34)
    ui.click_command(page, "Corriger le texte")
    _on_page(page, 90, 83)
    field = page.locator("#textedit-input")
    expect(field).to_have_value("Dossier")
    page.keyboard.type("Nouveau")
    expect(field).to_have_value("Nouveau")  # precondition: a new text typed for the chosen word
    expect(field).to_be_focused()

    trail = []
    # step 82 adds the button of the visual aids to the zoom bar: one more stop on the way back
    # step 99-notes: six more, those of the comments and of the presentation
    for _ in range(22):
        page.keyboard.press("Shift+Tab")
        page.wait_for_timeout(120)
        trail.append(page.evaluate(WHERE))

    stuck = len(set(trail[-4:])) == 1
    assert not questions and not stuck, (
        "Shift+Tab through the kept block must ask nothing and go on past it; "
        f"{len(questions)} question(s), focus after each press: {trail}, field {field.input_value()!r}")
    # Step 21 (recette 21, point 4): in « Corriger » the kept case is hidden, so the focus never
    # enters it and walks on to the thumbnails.
    assert "block" not in trail, trail
    assert any(w.startswith("thumbnails") for w in trail), trail
    expect(field).to_have_value("Nouveau")  # no input lost
    expect(area).to_have_js_property("value", "Bonjour saisie")

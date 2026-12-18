"""Step 20, validator (ergonomics, round 1): a page operation started from the column of thumbnails
drops the typed text of « Corriger le texte » without the question.

Defect: « Corriger le texte » armed, the word « Dossier » chosen, « Nouveau » typed and not
replaced. Then, from the column of thumbnails: « Tourner à droite » of the menu « … » of the
thumbnail, the key Suppr on a thumbnail, or a thumbnail dragged to another place. The operation is
done at once, and the chosen word, its frame and the typed text are gone, no question (the guard
of the page operations, pages.js `guarded`, asks only the case of « Texte », not the view of the
panel). The step's rule (recette 20: « Une saisie en cours » covers the field of « Corriger le
texte », points 2 to 6) is that no input in progress is lost without a question.

Expected: the question « Abandonner le texte en cours de modification ? » first; refused, the
document does not change (same revision), the word, its frame and « Nouveau » stay.
"""

from __future__ import annotations

import pytest
from playwright.sync_api import expect

from test_e10_saisie import QUESTION, TYPED, _chosen_word


def _menu_rotate(page):
    page.locator('.thumb[data-page="0"]').hover()
    page.locator('.thumb[data-page="0"] button[aria-label^="Actions"]').click()
    page.locator("[role=menu] [role=menuitem]").filter(has_text="Tourner à droite").first.click()


def _delete_key(page):
    page.locator('.thumb[data-page="1"]').focus()
    page.keyboard.press("Delete")


def _drag(page):
    a = page.locator('.thumb[data-page="0"]').bounding_box()
    b = page.locator('.thumb[data-page="1"]').bounding_box()
    x, y = a["x"] + a["width"] / 2, a["y"] + a["height"] / 2
    page.mouse.move(x, y)
    page.mouse.down()
    target = b["y"] + b["height"] * 0.9
    for k in range(1, 15):
        page.mouse.move(x, y + (target - y) * k / 14)
        page.wait_for_timeout(30)
    page.mouse.up()


GESTURES = {"menu_tourner": _menu_rotate, "suppr": _delete_key, "glisser": _drag}


@pytest.mark.parametrize("gesture", list(GESTURES))
def test_a_page_operation_of_the_thumbnails_asks_before_dropping_the_typed_text(page, ui, gesture):
    questions = []
    field = _chosen_word(page, ui, questions, accept=False)  # preconditions read inside
    revision = page.evaluate("Editor.state.doc.revision")
    GESTURES[gesture](page)
    page.wait_for_timeout(1000)
    assert questions == [QUESTION], f"{gesture}: questions asked {questions}"
    assert page.evaluate("Editor.state.doc.revision") == revision, f"{gesture}: the document changed"
    expect(field).to_be_visible()
    expect(field).to_have_value(TYPED)
    expect(page.locator("#textedit-frame")).to_be_visible()
    assert page.locator(".message.error").count() == 0, page.locator(".message.error").all_text_contents()


def test_the_question_accepted_lets_the_operation_go_on(page, ui):
    questions = []
    field = _chosen_word(page, ui, questions, accept=True)
    revision = page.evaluate("Editor.state.doc.revision")
    _menu_rotate(page)
    expect(page.locator(".message.success").last).to_contain_text("Rotation à droite")
    assert questions == [QUESTION], f"questions asked {questions}"
    assert page.evaluate("Editor.state.doc.revision") != revision
    expect(field).to_be_hidden()


# The rule lives in Editor.api (core.js), whichever module sends an operation that changes the
# document: here the call of the metadata of structure.js, made as that module makes it (its
# button is in a panel the view of the word hides), is asked too, and refused it leaves nothing.
def test_an_operation_of_another_module_asks_too(page, ui):
    questions = []
    field = _chosen_word(page, ui, questions, accept=False)
    revision = page.evaluate("Editor.state.doc.revision")
    code = page.evaluate("""async () => {
        const data = await Editor.api('/api/structure');
        try {
            await Editor.api('/api/structure/metadata', {json: {metadata: data.metadata, revision: data.revision}});
            return 'done';
        } catch (e) { return e.code; }
    }""")
    assert questions == [QUESTION], f"questions asked {questions}"
    assert code == "input_kept" and page.evaluate("Editor.state.doc.revision") == revision, code
    expect(field).to_have_value(TYPED)

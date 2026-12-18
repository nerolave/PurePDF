"""Step 20, defect B22 (validator, ergonomics, round 1): « Valider » chosen at « Rétablir » writes the
text but never does the « Rétablir » asked, and the step that could be redone is lost.

Defect: a text « Premier » added then undone (« Rétablir » has something to do), a new case of
« Texte » typed and not validated, then « Rétablir » of the bar (or Ctrl+Y): the question with three
answers appears; « Valider » writes the typed text, then the redo is refused with the error « Rien à
rétablir. » and « Premier » can no longer be brought back (a new step clears the steps to redo).

Expected (recette 20, point 1, without losing anything): at « Rétablir » the answer « Valider » is
not offered (it would make the gesture impossible) and the question says why; « Abandonner » drops
the case and the redo is done (« Premier » is back); « Revenir » keeps the case, its input and the
step to redo. At « Annuler », « Valider » stays offered: the text validated is then the step undone,
and « Rétablir » gives it back, so nothing is lost either.

Step 21 (recette 21, point 14): « Annuler » and « Rétablir » outside a case act on the document
without a question, and the case stays on its page with its input; the three-choice question is
gone, so the step to redo can no longer be lost by « Valider ». The three tests check that.
"""

from __future__ import annotations

import pytest
from playwright.sync_api import expect

import test_e19_texte_reeditable as T

DIALOG = "#input-dialog"


def _texts(page):
    return sorted(o["settings"]["text"] for o in T._objects(page) if o["editable"])


def _typed_case(page, ui):
    ui.command(page, "Texte").click()
    T._click_at(page, 0.5, 0.6)
    area = page.get_by_label(T.AREA)
    area.fill("En cours")
    if area.evaluate("(e) => e.value") != "En cours":
        raise RuntimeError("precondition: a text typed in the case")
    return area


def _undone_first(page, ui):
    T._open(page, ui)
    T._add(page, ui, "Premier")
    page.locator("#btn-undo").click()
    page.wait_for_function("Editor.state.doc.can_redo === true")
    if _texts(page) != [] or page.evaluate("Editor.state.doc.redo_label") != "Ajout de texte":
        raise RuntimeError("precondition: « Premier » undone, its step ready to be redone")


def _redo(page, how):
    if how == "bouton":
        page.locator("#btn-redo").click()
    else:
        page.locator("#viewer").focus()
        page.keyboard.press("Control+y")


def _no_question(page):
    page.wait_for_timeout(300)
    expect(page.locator(DIALOG)).to_be_hidden()


@pytest.mark.parametrize("how", ["bouton", "ctrl_y"])
def test_retablir_does_not_offer_valider_and_abandonner_does_the_redo(page, ui, how):
    """Step 21: « Rétablir » asks nothing, the redo is done and the case keeps its input."""
    _undone_first(page, ui)
    area = _typed_case(page, ui)
    _redo(page, how)
    page.wait_for_function("Editor.state.doc.can_redo === false")
    _no_question(page)
    errors = page.locator(".message.error").all_text_contents()
    assert "Rien à rétablir." not in errors, errors
    assert _texts(page) == ["Premier"], f"« Rétablir » was not done: texts {_texts(page)}"
    expect(page.locator(T.BLOCK)).to_have_count(1)
    expect(area).to_have_js_property("value", "En cours")


def test_retablir_revenir_keeps_the_case_and_the_step_to_redo(page, ui):
    """Step 21: neither « Rétablir » nor another page loses the case or the step redone."""
    _undone_first(page, ui)
    area = _typed_case(page, ui)
    page.locator("#btn-redo").click()
    page.wait_for_function("Editor.state.doc.can_redo === false")
    _no_question(page)
    expect(area).to_have_js_property("value", "En cours")
    assert _texts(page) == ["Premier"]
    page.locator('.thumb[data-page="1"]').click()
    expect(page.locator("#page-image")).to_have_attribute("data-page", "1")
    _no_question(page)
    expect(area).to_have_js_property("value", "En cours")


def test_annuler_valider_loses_nothing(page, ui):
    """Step 21: « Annuler » asks nothing; the case waits, « Rétablir » gives « Premier » back, and
    « Valider » then writes the case."""
    T._open(page, ui)
    T._add(page, ui, "Premier")
    area = _typed_case(page, ui)
    page.locator("#btn-undo").click()
    page.wait_for_function("Editor.state.doc.can_redo === true")
    _no_question(page)
    assert _texts(page) == [], f"« Annuler » did not undo « Premier »: {_texts(page)}"
    expect(area).to_have_js_property("value", "En cours")
    page.locator("#btn-redo").click()
    page.wait_for_function("Editor.state.doc.can_redo === false")
    assert _texts(page) == ["Premier"]
    area.focus()
    page.keyboard.press("Control+Enter")
    expect(page.locator(T.BLOCK)).to_have_count(0)
    page.wait_for_function("Editor.state.doc.undo_label === 'Ajout de texte'")
    for _ in range(50):
        if len(_texts(page)) == 2:
            break
        page.wait_for_timeout(100)
    assert _texts(page) == ["En cours", "Premier"], f"the text validated was lost: {_texts(page)}"

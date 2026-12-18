"""Step 20, defect B23 (validator, ergonomics, round 1): « Valider » of the question refused by the
engine keeps the case open but leaves the focus outside its field, on the thumbnail that started
the gesture.

Defect: a case of « Texte » typed with a size out of bounds (500), a click on the thumbnail of
page 2, « Valider » in the question: the error « La taille doit être comprise entre 2 et 144
points. » is shown and the case stays, as recette 20 point 1 asks, but the focus is on the
thumbnail « Page 2 ». The next key goes to the thumbnail (Entrée asks the question again, Suppr
deletes pages after it) instead of the case being corrected; the same after a reopened text
emptied (« Le texte est vide »).

Expected (recette 20, point 1): the case kept after a refused « Valider » keeps its input and gets
the focus back in its field, the caret at the end, as after « Revenir » (the gesture stops).

Step 21 (recette 21, point 10): a change of page asks nothing any more; the question that
validates is « Appliquer les textes en attente ? », here at Ctrl+S, and its « Oui » refused stops
the gesture, shows the page of the case and gives the focus back to its field, caret at the end.
"""

from __future__ import annotations

import pytest
from playwright.sync_api import expect

import test_e19_texte_reeditable as T

DIALOG = "#input-dialog"


def _new_too_big(page, ui):
    ui.command(page, "Texte").click()
    T._click_at(page, 0.3, 0.3)
    area = page.get_by_label(T.AREA)
    area.fill("Trop grand")
    page.get_by_label("Taille").fill("500")
    if area.evaluate("(e) => e.value") != "Trop grand" or page.get_by_label("Taille").input_value() != "500":
        raise RuntimeError("precondition: a text typed, a size out of bounds")
    return "Trop grand", "La taille doit être comprise entre 2 et 144 points."


def _reopened_emptied(page, ui):
    T._add(page, ui, "Rouvert")
    page.mouse.click(*T._centre(page, T._one(page, "Rouvert")))
    area = page.get_by_label(T.AREA)
    expect(area).to_have_js_property("value", "Rouvert")
    area.fill("")
    if area.evaluate("(e) => e.value") != "":
        raise RuntimeError("precondition: the reopened text emptied")
    return "", "Le texte est vide"


CASES = {"taille_500": _new_too_big, "rouvert_vide": _reopened_emptied}


@pytest.mark.parametrize("case", list(CASES))
def test_valider_refused_gives_the_focus_back_to_the_case(page, ui, case):
    T._open(page, ui)
    value, error = CASES[case](page, ui)
    area = page.get_by_label(T.AREA)

    # step 21: another page asks nothing; Ctrl+S from its thumbnail asks the pending texts,
    # « Oui » is refused by the engine, the gesture stops and the page of the case comes back
    page.locator('.thumb[data-page="1"]').click()
    expect(page.locator("#page-image")).to_have_attribute("data-page", "1")
    page.keyboard.press("Control+s")
    dialog = page.locator(DIALOG)
    expect(dialog).to_be_visible()
    dialog.get_by_role("button", name="Oui", exact=True).click()
    expect(page.locator(".message.error").last).to_contain_text(error)
    expect(area).to_have_js_property("value", value)
    page.wait_for_function("Editor.state.page === 0")
    page.wait_for_timeout(300)
    assert page.evaluate("Editor.state.doc.modified") is (case == "rouvert_vide"), "nothing saved"

    # the field is a contentEditable since step 27: the caret read from the selection, in letters
    where = page.evaluate("""() => { const a = document.activeElement;
        const s = getSelection(), r = s.rangeCount ? s.getRangeAt(0) : null;
        const at = (n, o) => { if (!r || !a.contains(n)) return null; const q = document.createRange();
          q.selectNodeContents(a); q.setEnd(n, o); return q.toString().length; };
        return {label: a.getAttribute('aria-label') || a.id || a.tagName,
                field: a.matches('.e03-text .e27-input'),
                start: r && at(r.startContainer, r.startOffset), end: r && at(r.endContainer, r.endOffset),
                length: a.textContent.length}; }""")
    assert where["field"], f"after the refused « Valider » the focus is on {where['label']!r}, not in the case"
    assert where["start"] == where["end"] == where["length"], f"the caret is not at the end: {where}"

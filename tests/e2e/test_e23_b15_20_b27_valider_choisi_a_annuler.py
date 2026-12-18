"""Step 23, B15 (B27 of step 20): after « Valider » then « Annuler », the last message is « Texte ajouté. ».

Defect: a text validated (« Texte ajouté. »), a second case typed, then « Annuler » of the bar: the
last text is undone, but « Annuler » shows no message, so the last line of the panel still says
« Texte ajouté. » while the text has just left the page; only the state of « Rétablir » tells it.

Expected (recette 23, point 9): after « Valider » then « Annuler », the last message says the
cancellation. Same for « Rétablir », which shows no message either.
"""

from __future__ import annotations

from playwright.sync_api import expect

import test_e19_texte_reeditable as T
import test_e21_cases_multiples as C


def test_undo_after_valider_says_what_was_undone_and_redo_what_was_redone(page, ui):
    C.confirms(page)
    T._open(page, ui)
    T._add(page, ui, "Premier")
    C.arm(page, ui)
    C.lay(page, 0.5, 0.5, "Second")
    if page.evaluate("Editor.state.doc.undo_label") != "Ajout de texte":
        raise RuntimeError("precondition: the last operation is not the text validated")
    page.locator("#btn-undo").click()
    page.wait_for_function("Editor.state.doc.can_redo")
    if [o["settings"]["text"] for o in C.editable(page)] != []:
        raise RuntimeError("precondition: the text validated is still in the document")
    last = page.locator("#messages > .message").last
    expect(last).not_to_have_text("Texte ajouté.")
    expect(last).to_contain_text("annulé")
    expect(last).to_contain_text("ajout de texte")
    page.locator("#btn-redo").click()
    page.wait_for_function("!Editor.state.doc.can_redo")
    last = page.locator("#messages > .message").last
    expect(last).to_contain_text("rétabli")
    expect(last).to_contain_text("ajout de texte")
    assert C.shown_cases(page) == ["Second"]

"""Step 23, B14 (B26 of step 20): the case of « Texte » asks a native question when the tool changes.

Defect (step 20): a case of « Texte » typed, a click on « Corriger » of the rail (or « Retour à
Ajouter ») asked window.confirm « Abandonner le texte en cours de modification ? » (OK / Annuler),
without « Valider », and not the question of the other gestures.

Expected (recette 23, point 9): no native question at the change of tool. Since step 21
(commit 568a21b) a change of task asks nothing and keeps the case open on its page, with its
text: this test holds that, so that no native two choice question comes back on that gesture.
"""

from __future__ import annotations

from playwright.sync_api import expect

import test_e19_texte_reeditable as T
import test_e21_cases_multiples as C


def test_another_task_of_the_rail_asks_no_native_question_and_keeps_the_text(page, ui):
    asked = C.confirms(page)
    T._open(page, ui)
    C.arm(page, ui)
    C.lay(page, 0.3, 0.3, "En cours")
    if asked["asked"]:
        raise RuntimeError(f"precondition: a question before the change of task: {asked['asked']}")
    back = page.get_by_role("button", name="Retour à Ajouter")
    if back.count() != 1 or not back.is_visible():
        raise RuntimeError("precondition: the panel of the case has no button « Retour à Ajouter »")
    back.click()
    page.wait_for_timeout(300)
    assert asked["asked"] == [], f"« Retour à Ajouter » asked a native question: {asked['asked']}"
    for task in ("Corriger", "Pages", "Ajouter"):
        ui.open_task(page, task)
        page.wait_for_timeout(300)
        assert asked["asked"] == [], f"« {task} » asked a native question: {asked['asked']}"
        expect(page.locator("#input-dialog")).to_be_hidden()
    assert C.shown_cases(page) == ["En cours"]

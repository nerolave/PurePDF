"""Step 50, validator t1 (ergonomics): « Tout créer sur le document » stops without a word when
the user changes task (« Pages », then back to « Formulaire ») or goes to « Remplir » during the
detection.

Recette 50, points 5 and 6: the detection runs page by page « sans figer la fenêtre », and only
« Arrêter » stops it, saying « Détection arrêtée : aucun champ n'a été créé. ». Going to
« Remplir » (the other part of the same menu) while the progress « Détection : page N sur M »
shows drops the run (clearDetection sets ``whole`` to null): no field is created and no message
says so. A change of task (the rail, « Pages », then « Formulaire » again) drops it the same way. The user who comes back to « Préparer » finds nothing and is never told.

Expected: either the detection goes on and creates the fields, or a message says that nothing
was created. Both are admitted.
"""

from __future__ import annotations

import re

from playwright.sync_api import expect

from fixtures import e50_pdfs

MODE = '[role=group][aria-label="Partie du formulaire"]'
FOUND = '[role=region][aria-label="Champs détectés"]'
PER_PAGE = e50_pdfs.PROPOSALS_PER_PAGE

SLOW_JS = """(ms) => {
  const real = window.fetch;
  window.fetch = async (url, init) => {
    if (String(url).includes('/api/formprep/detect?page=')) await new Promise((r) => setTimeout(r, ms));
    return real(url, init);
  };
}"""


def _fields(page) -> list:
    return page.evaluate("async () => (await Editor.api('/api/formprep/fields')).fields")


def _start(page, ui):
    ui.open_bytes(page, "fiches.pdf", e50_pdfs.flat_pages(4, blank=(2,)))
    ui.wait_open(page, "fiches.pdf", 4)
    ui.open_task(page, "Formulaire")
    page.locator(MODE).get_by_role("button", name="Préparer", exact=True).click()
    page.get_by_role("toolbar", name="Outils de préparation").get_by_role(
        "button", name="Détecter les champs", exact=True).click()
    expect(page.locator(FOUND)).to_contain_text("Page 1 : 9 propositions")
    page.evaluate(SLOW_JS, 500)
    page.locator(FOUND).get_by_role("button", name="Tout créer sur le document", exact=True).click()
    # precondition: the detection on the document is under way
    expect(page.locator(FOUND).get_by_role("status")).to_have_text(re.compile(r"^Détection : page [1-3] sur 4$"))
    return page.locator(".message").count()


def _check(page, messages_before, gesture):
    # four pages at 500 ms each, then the write: 5 s are well enough
    page.wait_for_timeout(5000)
    created = len(_fields(page))
    said = [page.locator(".message").nth(i).inner_text()
            for i in range(messages_before, page.locator(".message").count())]
    told = any("aucun champ" in s.lower() or "champs créés" in s for s in said)
    assert created == 3 * PER_PAGE or told, f"{created} fields created and no message after {gesture}: {said}"


def test_a_change_of_task_during_the_detection_creates_the_fields_or_says_nothing_was(page, ui):
    before = _start(page, ui)
    ui.open_task(page, "Pages")
    page.wait_for_timeout(500)
    ui.open_task(page, "Formulaire")
    _check(page, before, "« Pages » then « Formulaire »")


def test_going_to_remplir_during_the_detection_creates_the_fields_or_says_nothing_was(page, ui):
    before = _start(page, ui)
    page.locator(MODE).get_by_role("button", name="Remplir", exact=True).click()
    _check(page, before, "leaving for « Remplir »")

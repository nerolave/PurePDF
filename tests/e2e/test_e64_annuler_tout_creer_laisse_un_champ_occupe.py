"""Step 64, ergonomics validator t1: after « Tout créer » then « Annuler », the panel « Champs
détectés » says a field holds every zone found, while the page has no field left.

On the flat form of tests/fixtures/e30_pdfs.py, « Détecter les champs » finds nine proposals;
« Tout créer » turns them into nine fields and the panel reads « Plus aucune proposition : un champ
occupe chaque zone trouvée. » (the fix of 30/B09). « Annuler » of the top bar then removes the nine
fields (« Opération annulée : créer 9 champs. », GET /api/formprep/fields lists none), yet the panel,
still open, keeps saying that a field holds every zone found, and offers no proposal to create again.

Expected: once the creation is undone, the panel no longer says that a field holds each zone (it
shows the proposals again, closes, or says the fields were removed).
"""

from __future__ import annotations

from playwright.sync_api import expect

from fixtures import e30_pdfs
from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401

MODE = '[role=group][aria-label="Partie du formulaire"]'
FOUND = '[role=region][aria-label="Champs détectés"]'
CLAIM = "un champ occupe chaque zone trouvée"


class PreconditionError(Exception):
    pass


def _fields(page) -> int:
    return len(page.evaluate("Editor.api('/api/formprep/fields')")["fields"])


def test_after_undoing_tout_creer_the_panel_does_not_say_a_field_holds_each_zone(page, ui):
    ui.open_bytes(page, "fiche.pdf", e30_pdfs.flat_form())
    ui.wait_open(page, "fiche.pdf", 1)
    ui.open_task(page, "Formulaire")
    page.locator(MODE).get_by_role("button", name="Préparer", exact=True).click()
    page.get_by_role("toolbar", name="Outils de préparation").get_by_role(
        "button", name="Détecter les champs", exact=True).click()
    found = page.locator(FOUND)
    expect(found).to_contain_text("Page 1 : 9 propositions")
    found.get_by_role("button", name="Tout créer", exact=True).click()
    for _ in range(100):
        if _fields(page) == 9:
            break
        page.wait_for_timeout(100)
    else:
        raise PreconditionError("« Tout créer » creates the nine fields")
    page.locator("#btn-undo").click()
    for _ in range(100):
        if _fields(page) == 0:
            break
        page.wait_for_timeout(100)
    else:
        raise PreconditionError("« Annuler » removes the nine fields")
    page.wait_for_timeout(800)
    if not found.is_visible():
        return  # the panel closed: nothing misleading is left
    text = found.inner_text()
    assert CLAIM not in text, f"no field is left on the page, yet the panel says: {text!r}"

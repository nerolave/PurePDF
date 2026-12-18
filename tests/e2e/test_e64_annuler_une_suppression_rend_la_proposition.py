"""Step 64, ergonomics validator t3: « Annuler » of the deletion of a moved field brings the field back,
yet its proposal stays offered beside it.

On the flat form of tests/fixtures/e30_pdfs.py, « Détecter les champs » finds nine proposals. A click
on the proposal « Nom » creates the field « Nom », moved 30 points up (Maj+Flèche haut three times),
off its zone: « Nom » is not offered (fix of B28). The field is deleted (Suppr): « Nom » is offered
again, rightly. « Annuler » brings the field back where it was moved, but the proposal « Nom » stays
offered, and a click on it or « Tout créer » would make a second field « Nom2 ».

Same cause as the known limit of « Annuler » then « Rétablir » (the tie is let go when the field
leaves, and a field given back by the history is hidden only by overlap), reached here by the commoner
gesture « Annuler » of a deletion.

Expected: once the field made from « Nom » exists again, its proposal is not offered.
"""

from __future__ import annotations

from playwright.sync_api import expect

from fixtures import e30_pdfs
from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401

MODE = '[role=group][aria-label="Partie du formulaire"]'
FOUND = '[role=region][aria-label="Champs détectés"]'
PROPOSAL = "#formprep-layer .e30-prop"
NOM = PROPOSAL + '[data-name="Nom"]'


class PreconditionError(Exception):
    pass


def _fields(page):
    return page.evaluate("Editor.api('/api/formprep/fields')")["fields"]


def _wait(page, cond, what):
    for _ in range(100):
        fields = _fields(page)
        if cond(fields):
            return fields
        page.wait_for_timeout(100)
    raise PreconditionError(what)


def test_annuler_of_a_deletion_hides_the_proposal_again(page, ui):
    ui.open_bytes(page, "fiche.pdf", e30_pdfs.flat_form())
    ui.wait_open(page, "fiche.pdf", 1)
    ui.open_task(page, "Formulaire")
    page.locator(MODE).get_by_role("button", name="Préparer", exact=True).click()
    page.get_by_role("toolbar", name="Outils de préparation").get_by_role(
        "button", name="Détecter les champs", exact=True).click()
    try:
        expect(page.locator(PROPOSAL)).to_have_count(9)
        page.locator(NOM).click()
        made = _wait(page, lambda f: len(f) == 1, "a click on « Nom » creates its field")[0]
        page.locator('.e29-field[data-name="Nom"]').click()
        for _ in range(3):
            page.keyboard.press("Shift+ArrowUp")
            page.wait_for_timeout(80)
        moved = _wait(page, lambda f: len(f) == 1 and f[0]["rect"][3] <= made["rect"][1],
                      "« Nom » is moved off its zone")[0]
        page.wait_for_timeout(800)
        expect(page.locator(NOM)).to_have_count(0)
        page.locator('.e29-field[data-name="Nom"]').click()
        page.keyboard.press("Delete")
        _wait(page, lambda f: len(f) == 0, "Suppr deletes « Nom »")
        expect(page.locator(NOM)).to_have_count(1)
        page.locator("#btn-undo").click()
        back = _wait(page, lambda f: len(f) == 1, "« Annuler » brings « Nom » back")[0]
    except AssertionError as e:
        raise PreconditionError(str(e)) from e
    if back["name"] != "Nom" or back["rect"] != moved["rect"]:
        raise PreconditionError(f"the field back is « Nom » where it was moved ({back}, {moved})")
    page.wait_for_timeout(800)
    offered = page.locator(NOM).count()
    panel = page.locator(FOUND).inner_text()
    assert offered == 0, (
        f"the field « Nom » is back at {back['rect']} after « Annuler », yet its proposal is offered "
        f"again; panel: {panel!r}")

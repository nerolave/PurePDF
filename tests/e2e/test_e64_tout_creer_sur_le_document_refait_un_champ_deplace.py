"""Step 64, ergonomics validator t3: « Tout créer sur le document » makes a second field « Nom2 »
for a proposal whose field was created then moved off its zone.

On the flat form of tests/fixtures/e30_pdfs.py, « Détecter les champs » finds nine proposals. A click
on the proposal « Nom » creates the field « Nom »; moved 30 points up (Maj+Flèche haut three times),
it no longer lies on its zone, and the panel no longer offers « Nom » (fix of B28). « Tout créer sur le
document » then creates a field « Nom2 » on the old zone of « Nom », beside the eight other fields.

Distinct from B28: the panel and « Tout créer » of the page keep « Nom » hidden; « Tout créer sur le
document » forgets it.

Expected: while the field made from the proposal « Nom » exists, no gesture of the detection makes a
second field for it: the document ends with one field per proposal, none named « Nom2 ».
"""

from __future__ import annotations

from playwright.sync_api import expect

from fixtures import e30_pdfs
from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401

MODE = '[role=group][aria-label="Partie du formulaire"]'
FOUND = '[role=region][aria-label="Champs détectés"]'
PROPOSAL = "#formprep-layer .e30-prop"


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


def test_create_on_the_document_does_not_remake_a_moved_field(page, ui):
    ui.open_bytes(page, "fiche.pdf", e30_pdfs.flat_form())
    ui.wait_open(page, "fiche.pdf", 1)
    ui.open_task(page, "Formulaire")
    page.locator(MODE).get_by_role("button", name="Préparer", exact=True).click()
    page.get_by_role("toolbar", name="Outils de préparation").get_by_role(
        "button", name="Détecter les champs", exact=True).click()
    try:
        expect(page.locator(PROPOSAL)).to_have_count(9)
        page.locator(PROPOSAL + '[data-name="Nom"]').click()
        before = _wait(page, lambda f: len(f) == 1, "a click on « Nom » creates its field")[0]["rect"]
        page.locator('.e29-field[data-name="Nom"]').click()
        for _ in range(3):
            page.keyboard.press("Shift+ArrowUp")
            page.wait_for_timeout(80)
        _wait(page, lambda f: len(f) == 1 and f[0]["rect"][3] <= before[1], "« Nom » is moved off its zone")
        page.wait_for_timeout(800)
        expect(page.locator(PROPOSAL + '[data-name="Nom"]')).to_have_count(0)
        expect(page.locator(PROPOSAL)).to_have_count(8)
    except AssertionError as e:
        raise PreconditionError(str(e)) from e
    page.locator(FOUND).get_by_role("button", name="Tout créer sur le document", exact=True).click()
    fields = _wait(page, lambda f: len(f) >= 9, "« Tout créer sur le document » creates the eight others")
    page.wait_for_timeout(1000)
    names = sorted(f["name"] for f in _fields(page))
    assert len(names) == 9 and "Nom2" not in names, (
        f"the field « Nom » exists (moved off its zone), yet « Tout créer sur le document » made "
        f"{len(names)} fields: {names}")

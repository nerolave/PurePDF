"""Step 64, ergonomics validator t2: a field created from a proposal, then moved off its zone, makes
the panel offer that proposal again, and « Tout créer » would create a second field « Nom2 ».

On the flat form of tests/fixtures/e30_pdfs.py, « Détecter les champs » finds nine proposals. A click
on the proposal « Nom » creates the field « Nom » (eight proposals left). The field, chosen, is moved
30 points up by Maj+Flèche haut three times: it no longer lies on its zone. Since the fix of B24
(formprep.js keeps a created proposal in the detection, hidden only while a field covers it), the
proposal « Nom » comes back in green dots and the panel says « Page 1 : 9 propositions »; a click on
it, or « Tout créer », creates « Nom2 » at the old place. Before that fix the created proposal left
the detection and moving its field offered nothing.

Expected: while the field made from a proposal exists, that proposal is not offered again.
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


def test_a_moved_field_does_not_bring_back_its_own_proposal(page, ui):
    ui.open_bytes(page, "fiche.pdf", e30_pdfs.flat_form())
    ui.wait_open(page, "fiche.pdf", 1)
    ui.open_task(page, "Formulaire")
    page.locator(MODE).get_by_role("button", name="Préparer", exact=True).click()
    page.get_by_role("toolbar", name="Outils de préparation").get_by_role(
        "button", name="Détecter les champs", exact=True).click()
    expect(page.locator(PROPOSAL)).to_have_count(9)
    page.locator(PROPOSAL + '[data-name="Nom"]').click()
    for _ in range(100):
        if len(_fields(page)) == 1:
            break
        page.wait_for_timeout(100)
    else:
        raise PreconditionError("a click on the proposal « Nom » creates its field")
    expect(page.locator(PROPOSAL)).to_have_count(8)
    before = _fields(page)[0]["rect"]
    page.locator('.e29-field[data-name="Nom"]').click()
    for _ in range(3):
        page.keyboard.press("Shift+ArrowUp")
        page.wait_for_timeout(80)
    for _ in range(100):
        after = _fields(page)[0]["rect"]
        if after[3] <= before[1]:
            break
        page.wait_for_timeout(100)
    else:
        raise PreconditionError(f"the field « Nom » is moved off its zone ({before} -> {after})")
    if len(_fields(page)) != 1:
        raise PreconditionError("the move keeps one field")
    page.wait_for_timeout(800)
    offered = page.locator(PROPOSAL + '[data-name="Nom"]').count()
    panel = page.locator(FOUND).inner_text()
    assert offered == 0, (
        f"the field « Nom » exists (moved to {after}), yet its proposal is offered again; panel: {panel!r}")

"""Step 64, ergonomics validator t4: after Échap then « Détecter les champs » again, the proposal of a
field created then moved is offered again beside its field.

On the flat form of tests/fixtures/e30_pdfs.py, « Détecter les champs » finds nine proposals. A click
on the proposal « Nom » creates the field « Nom », moved 30 points up (Maj+Flèche haut three times),
off its zone: « Nom » is not offered (fix of B28). Échap clears the proposals, and a click on
« Détecter les champs » detects again: the field « Nom » still exists, moved, yet the proposal « Nom »
is offered again (nine proposals), and a click on it or « Tout créer » would make a second field.

Expected: while the field made from « Nom » exists, a new detection does not offer « Nom » again.
"""

from __future__ import annotations

import pytest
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


def _detect(page):
    page.get_by_role("toolbar", name="Outils de préparation").get_by_role(
        "button", name="Détecter les champs", exact=True).click()


def test_a_new_detection_keeps_the_proposal_of_a_moved_field_hidden(page, ui):
    ui.open_bytes(page, "fiche.pdf", e30_pdfs.flat_form())
    ui.wait_open(page, "fiche.pdf", 1)
    ui.open_task(page, "Formulaire")
    page.locator(MODE).get_by_role("button", name="Préparer", exact=True).click()
    _detect(page)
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
        expect(page.locator(NOM)).to_have_count(0)
        page.keyboard.press("Escape")  # the field is no longer chosen
        page.keyboard.press("Escape")  # the proposals leave
        expect(page.locator(PROPOSAL)).to_have_count(0)
        _detect(page)
        expect(page.locator(PROPOSAL + '[data-name="Prénom"]')).to_have_count(1)
    except AssertionError as e:
        raise PreconditionError(str(e)) from e
    fields = _fields(page)
    if len(fields) != 1 or fields[0]["name"] != "Nom" or fields[0]["rect"] != moved["rect"]:
        raise PreconditionError(f"the field « Nom » still stands where it was moved ({fields}, {moved})")
    page.wait_for_timeout(800)
    offered = page.locator(NOM).count()
    panel = page.locator(FOUND).inner_text()
    assert offered == 0, (
        f"the field « Nom » still exists at {moved['rect']}, yet a new detection offers its proposal "
        f"again; panel: {panel!r}")

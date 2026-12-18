"""Step 64, ergonomics validator t3: a click on one proposal ties another proposal to a field drawn
over it, so that proposal stays hidden once that field is moved away.

On the flat form of tests/fixtures/e30_pdfs.py, « Détecter les champs » finds nine proposals. A field
« Trace » is made on the zone of « Prénom » (as a field drawn by hand): « Prénom » is hidden, covered.
Moved 60 points up, « Trace » leaves the zone and « Prénom » is offered again (control, first test).
But if a click on the proposal « Nom » comes between, tieCreated of formprep.js ties « Prénom » to
« Trace » too, a field never made from it: moved away, « Trace » keeps « Prénom » hidden (second test).

Expected: a proposal is hidden by a field moved elsewhere only when that field was made from it;
whether « Prénom » comes back does not depend on a click on another proposal.
"""

from __future__ import annotations

from playwright.sync_api import expect

from fixtures import e30_pdfs
from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401

MODE = '[role=group][aria-label="Partie du formulaire"]'
FOUND = '[role=region][aria-label="Champs détectés"]'
PROPOSAL = "#formprep-layer .e30-prop"
PRENOM = PROPOSAL + '[data-name="Prénom"]'

DRAW = """async () => {
  const det = await Editor.api('/api/formprep/detect');
  const r = det.pages[0].proposals.find((p) => p.name === 'Prénom').rect;
  const read = await Editor.api('/api/formprep/fields');
  await Editor.api('/api/formprep/create', {json: {page: 0, kind: 'text', rect: r, name: 'Trace',
    doc_token: read.doc_token}});
  await Editor.refresh();
  return r; }"""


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


def _trace_moved_away(page, click_nom):
    ui_count = 2 if click_nom else 1
    try:
        expect(page.locator(PROPOSAL)).to_have_count(9)
        zone = page.evaluate(DRAW)
        _wait(page, lambda f: len(f) == 1, "the field « Trace » is made on the zone of « Prénom »")
        expect(page.locator(PRENOM)).to_have_count(0)
        if click_nom:
            page.locator(PROPOSAL + '[data-name="Nom"]').click()
            _wait(page, lambda f: len(f) == 2, "a click on « Nom » creates its field")
            expect(page.locator(PROPOSAL)).to_have_count(7)
        page.locator('.e29-field[data-name="Trace"]').click()
        for _ in range(6):
            page.keyboard.press("Shift+ArrowUp")
            page.wait_for_timeout(80)

        def away(fields):
            t = [f for f in fields if f["name"] == "Trace"]
            return len(fields) == ui_count and t and t[0]["rect"][3] <= zone[1]
        _wait(page, away, "« Trace » is moved off the zone of « Prénom »")
    except AssertionError as e:
        raise PreconditionError(str(e)) from e
    page.wait_for_timeout(800)
    return page.locator(PRENOM).count(), page.locator(FOUND).inner_text()


def test_control_a_drawn_field_moved_away_gives_back_the_proposal(page, ui):
    ui.open_bytes(page, "fiche.pdf", e30_pdfs.flat_form())
    ui.wait_open(page, "fiche.pdf", 1)
    ui.open_task(page, "Formulaire")
    page.locator(MODE).get_by_role("button", name="Préparer", exact=True).click()
    page.get_by_role("toolbar", name="Outils de préparation").get_by_role(
        "button", name="Détecter les champs", exact=True).click()
    offered, panel = _trace_moved_away(page, click_nom=False)
    assert offered == 1, f"« Prénom » is not offered once « Trace » left its zone; panel: {panel!r}"


def test_a_click_on_another_proposal_does_not_tie_it_to_a_drawn_field(page, ui):
    ui.open_bytes(page, "fiche.pdf", e30_pdfs.flat_form())
    ui.wait_open(page, "fiche.pdf", 1)
    ui.open_task(page, "Formulaire")
    page.locator(MODE).get_by_role("button", name="Préparer", exact=True).click()
    page.get_by_role("toolbar", name="Outils de préparation").get_by_role(
        "button", name="Détecter les champs", exact=True).click()
    offered, panel = _trace_moved_away(page, click_nom=True)
    assert offered == 1, (
        "« Trace » was drawn on « Prénom », not made from it, and moved away; after a click on « Nom », "
        f"« Prénom » stays hidden (it comes back without that click); panel: {panel!r}")

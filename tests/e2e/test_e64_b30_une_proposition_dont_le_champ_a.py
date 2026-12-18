"""Step 64, review t3, defect B30: a proposal whose field was undone stays hidden when another field,
drawn elsewhere, gets the same xref.

On the flat form of tests/fixtures/e30_pdfs.py, « Détecter les champs » finds nine proposals. A click
on the proposal « Nom » creates its field, and formprep.js ties the proposal to that field by its
xref (fix of B28). « Annuler » removes the field: the document comes back to its former state, and
the next object written takes the free number again. A field then made far from the zone of « Nom »
gets that same xref, and the tie, never cleared, hides the proposal « Nom » again.

Expected: once the field made from a proposal is gone, the proposal is offered again, whatever
field is made afterwards elsewhere on the page.
"""

from __future__ import annotations

from playwright.sync_api import expect

from fixtures import e30_pdfs
from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401

MODE = '[role=group][aria-label="Partie du formulaire"]'
PROPOSAL = "#formprep-layer .e30-prop"
FOUND = '[role=region][aria-label="Champs détectés"]'

# a text field in the bottom left corner of the page, far from every proposal of the flat form
CREATE = """async () => {
  const read = await Editor.api('/api/formprep/fields');
  const reply = await Editor.api('/api/formprep/create', {json: {page: 0, kind: 'text',
    rect: [20, 780, 120, 800], name: 'Ailleurs', doc_token: read.doc_token}});
  await Editor.refresh();
  return reply.field.xref; }"""


class PreconditionError(Exception):
    pass


def _fields(page):
    return page.evaluate("Editor.api('/api/formprep/fields')")["fields"]


def _wait_count(page, n, what):
    for _ in range(100):
        fields = _fields(page)
        if len(fields) == n:
            return fields
        page.wait_for_timeout(100)
    raise PreconditionError(what)


def test_a_proposal_whose_field_was_undone_is_offered_after_another_field_takes_its_xref(page, ui):
    try:
        ui.open_bytes(page, "fiche.pdf", e30_pdfs.flat_form())
        ui.wait_open(page, "fiche.pdf", 1)
        ui.open_task(page, "Formulaire")
        page.locator(MODE).get_by_role("button", name="Préparer", exact=True).click()
        page.get_by_role("toolbar", name="Outils de préparation").get_by_role(
            "button", name="Détecter les champs", exact=True).click()
        expect(page.locator(PROPOSAL)).to_have_count(9)
        page.locator(PROPOSAL + '[data-name="Nom"]').click()
        made = _wait_count(page, 1, "a click on the proposal « Nom » creates its field")[0]
        expect(page.locator(PROPOSAL)).to_have_count(8)
        page.locator("#btn-undo").click()
        _wait_count(page, 0, "« Annuler » removes the field « Nom »")
        expect(page.locator(PROPOSAL)).to_have_count(9)
        other = page.evaluate(CREATE)
        fields = _wait_count(page, 1, "the field « Ailleurs » is created")
    except AssertionError as e:
        raise PreconditionError(str(e)) from e
    if other != made["xref"]:
        raise PreconditionError(f"the engine gives the field elsewhere a new xref ({other}, not {made['xref']})")
    page.wait_for_timeout(800)
    offered = page.locator(PROPOSAL + '[data-name="Nom"]').count()
    panel = page.locator(FOUND).inner_text()
    assert offered == 1, (
        f"the field of « Nom » is gone and xref {other} now belongs to {fields[0]['name']!r} at "
        f"{fields[0]['rect']}, yet the proposal « Nom » is not offered; panel: {panel!r}")

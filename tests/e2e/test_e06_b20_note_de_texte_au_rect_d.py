"""Step 06, point 10, B20 (security pass of turn 5, probe ``zero_note``): a text note whose
/Rect has a null area (a point, or a segment), set inside the zone.

Defect: "Tout appliquer", confirmed, then "Enregistrer": ``Rect.intersects`` takes an empty
rectangle for one that touches nothing, so the note stays on the page with its text
(/Contents) in the written file.

Expected (rule of ``apply_redactions``: a rectangle of null area that lies in the zone
touches it): the note is removed like a note of normal size; its text is in no object
nor in the bytes of the written file. A null rectangle out of the zone stays.
"""

from __future__ import annotations

import pymupdf
import pytest
from playwright.sync_api import expect

from fixtures.e06_pdfs import file_holders
from test_e06_panneau_structure import answer_dialogs, open_path, panel

SECRET = "Secret-4521"
KEPT = "Note-hors-zone"
ZONE = pymupdf.Rect(60, 190, 290, 230)
# /Rect values in the space of the file (y up, page height 842): inside the zone.
SHAPES = {"point": "[100 637 100 637]", "segment": "[100 637 180 637]",
          "vertical": "[100 620 100 640]"}


def zero_note_pdf(shape: str) -> bytes:
    """One page: a line of text, a note holding SECRET whose /Rect has a null area inside
    the zone, a note holding KEPT with a null /Rect far from the zone, a Redact
    annotation (not applied) over the zone."""
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    page.insert_text((72, 100), "Notes", fontsize=14, fontname="helv")
    inside = page.add_text_annot((100, 205), SECRET)
    doc.xref_set_key(inside.xref, "Rect", SHAPES[shape])
    outside = page.add_text_annot((400, 600), KEPT)
    doc.xref_set_key(outside.xref, "Rect", "[400 200 400 200]")
    page.add_redact_annot(ZONE)
    data = doc.tobytes(garbage=3, deflate=True)
    doc.close()
    return data


def notes(doc: pymupdf.Document) -> list[str]:
    return [a.info["content"] for a in doc[0].annots(types=[pymupdf.PDF_ANNOT_TEXT])]


@pytest.mark.parametrize("shape", list(SHAPES))
def test_apply_all_removes_a_note_of_null_area_inside_the_zone(page, tmp_path, shape, ui):
    path = tmp_path / f"note-nulle-{shape}.pdf"
    path.write_bytes(zero_note_pdf(shape))
    with pymupdf.open(str(path)) as doc:
        if sorted(notes(doc)) != sorted([SECRET, KEPT]):
            raise RuntimeError(f"precondition: two notes expected: {notes(doc)}")
    if not file_holders(path.read_bytes(), SECRET):
        raise RuntimeError("precondition: the scan of the bytes does not see the secret")

    open_path(page, path, ui=ui)
    seen = answer_dialogs(page, accept=True)
    panel(page).get_by_role("button", name="Tout appliquer").click()
    expect(panel(page)).to_contain_text("Aucun caviardage en attente.")
    if len(seen) != 1 or "sera effacé" not in seen[0]:
        raise RuntimeError(f"precondition: one confirmation of the erasing expected: {seen}")
    page.locator("#btn-save-menu").click()
    page.locator("#btn-save").click()
    expect(page.locator(".message.success").last).to_contain_text("Document enregistré")

    with pymupdf.open(str(path)) as doc:
        assert notes(doc) == [KEPT], f"notes left on the page: {notes(doc)}"
    data = path.read_bytes()
    places = file_holders(data, SECRET)
    assert not places, f"bytes of the written file still holding {SECRET!r}: {places}"
    assert file_holders(data, KEPT), "the note out of the zone is gone from the file"

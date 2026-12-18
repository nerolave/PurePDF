"""Step 06, point 10 (security pass of turn 6, targeted on ``_zones``, ``_annot_rect`` and
``_pdf_numbers``): a /Rect array of five numbers, on the Redact annotation (the zone) or
on the form field under it (the object). MuPDF reads the first four numbers and ignores
the fifth: it draws the field and erases the text of the zone at the right place.

Defect: "Tout appliquer", confirmed, then "Enregistrer": the Redact annotation is applied
(it leaves the page, the text under it is erased), but ``_annot_rect`` refuses an array
whose length is not 4 and returns None. For the zone, ``_zones`` then gives
``_remove_touching`` an empty rectangle, which touches nothing; for the field, the field
is skipped. Either way the form field under the zone stays on the page with its value, in
the bytes of the written file. Distinct from B18 (a /Rect given by reference, now read):
here the array is direct, its length is what the engine and MuPDF read differently.

Expected (point 10 and rule 1 of ``apply_redactions``: nothing that touches an applied
zone stays): the field under the zone is removed, its value is in no object nor in the
bytes of the written file, as for the same zone written with a /Rect of four numbers.
"""

from __future__ import annotations

import pymupdf
import pytest
from playwright.sync_api import expect

from fixtures.e06_pdfs import file_holders
from test_e06_panneau_structure import answer_dialogs, open_path, panel

SECRET = "Secret-7731"
FIELD = pymupdf.Rect(72, 200, 272, 220)
ZONE = pymupdf.Rect(60, 190, 290, 230)


def five_numbers_pdf(holder: str) -> bytes:
    """One page: a line of text, a text field filled with SECRET, a Redact annotation (not
    applied) over the field; a fifth number appended to the /Rect of ``holder``, or for
    ``field_null`` the last number of the field replaced by null (MuPDF reads 0 there)."""
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    page.insert_text((72, 100), "Formulaire", fontsize=14, fontname="helv")
    field = pymupdf.Widget()
    field.field_type = pymupdf.PDF_WIDGET_TYPE_TEXT
    field.field_name = "nom"
    field.field_value = SECRET
    field.rect = FIELD
    widget = page.add_widget(field)
    annot = page.add_redact_annot(ZONE)
    xref = annot.xref if holder == "zone" else widget.xref
    numbers = doc.xref_get_key(xref, "Rect")[1].strip("[]").split()
    numbers = numbers[:3] + ["null"] if holder == "field_null" else numbers + ["0"]
    doc.xref_set_key(xref, "Rect", "[" + " ".join(numbers) + "]")
    data = doc.tobytes(garbage=0, deflate=True)
    doc.close()
    return data


@pytest.mark.parametrize("holder", ["zone", "field", "field_null"])
def test_apply_all_removes_the_field_when_a_rect_has_five_numbers(page, tmp_path, holder, ui):
    path = tmp_path / f"rect-cinq-{holder}.pdf"
    path.write_bytes(five_numbers_pdf(holder))
    # Precondition, read apart on the file: the /Rect of the holder has five numbers,
    # MuPDF reads the zone and the field at their places, and the zone covers the field
    # that holds SECRET.
    with pymupdf.open(str(path)) as doc:
        p = doc[0]
        widgets = list(p.widgets())
        if [(w.field_name, w.field_value) for w in widgets] != [("nom", SECRET)]:
            raise RuntimeError("precondition: the field does not hold the secret")
        redacts = list(p.annots(types=[pymupdf.PDF_ANNOT_REDACT]))
        if len(redacts) != 1:
            raise RuntimeError("precondition: one Redact expected")
        xref = redacts[0].xref if holder == "zone" else widgets[0].xref
        kind, value = doc.xref_get_key(xref, "Rect")
        items = value.strip("[]").split()
        if holder == "field_null":
            if kind != "array" or len(items) != 4 or items[3] != "null":
                raise RuntimeError(f"precondition: the /Rect of the field does not end by null: {value}")
            # MuPDF reads null as 0 (the bottom of the page in the file): on screen the field
            # then reaches from its bottom edge down to the bottom of the page, into the zone.
            field = pymupdf.Rect(FIELD.x0, FIELD.y1, FIELD.x1, 842)
        elif kind != "array" or len(items) != 5:
            raise RuntimeError(f"precondition: the /Rect of the {holder} is not five numbers: {value}")
        else:
            field = FIELD
        if pymupdf.Rect(redacts[0].rect) != ZONE or pymupdf.Rect(widgets[0].rect) != field:
            raise RuntimeError(f"precondition: MuPDF does not read the rectangles: "
                               f"{redacts[0].rect}, {widgets[0].rect}")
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
        if any(True for _a in doc[0].annots(types=[pymupdf.PDF_ANNOT_REDACT])):
            raise RuntimeError("precondition: the redaction was not applied in the written file")
        kept = [(w.field_name, w.field_value) for w in doc[0].widgets()]
        assert not kept, f"the field under the applied zone stays in the written file: {kept}"
    places = file_holders(path.read_bytes(), SECRET)
    assert not places, f"bytes of the written file still holding {SECRET!r}: {places}"

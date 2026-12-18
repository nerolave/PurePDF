"""Step 06, point 10, B18 (security pass of turn 5, targeted on ``_zones`` and
``_annot_rect``): a /Rect that is an indirect object (``/Rect 12 0 R``, legal in PDF: any
value may be an indirect reference), on the Redact annotation (the zone) or on the form
field under it (the object).

Defect: "Tout appliquer", confirmed, then "Enregistrer": the Redact annotation is applied
(it leaves the page, the text under it is erased), but ``_annot_rect`` reads the raw /Rect
of the file and takes a reference for "no rectangle". For the zone, the zone given to
``_remove_touching`` is an empty rectangle, which touches nothing; for the object, the
field is never compared with the zone. Either way the form field under the zone stays on
the page with its value, drawn under the zone in the written file.

Expected (point 10 and the rule of ``apply_redactions``: a number is read through a
reference): the field under the zone is removed, its value is in no object nor in the
bytes of the written file, as for the same zone written with a direct /Rect (test of B08).
"""

from __future__ import annotations

import pymupdf
import pytest
from playwright.sync_api import expect

from fixtures.e06_pdfs import file_holders
from test_e06_panneau_structure import answer_dialogs, open_path, panel

SECRET = "Secret-2958"
FIELD = pymupdf.Rect(72, 200, 272, 220)
ZONE = pymupdf.Rect(60, 190, 290, 230)


def holders(doc: pymupdf.Document) -> list[int]:
    """xrefs whose object or decompressed stream holds SECRET (plain, hex or UTF-16)."""
    forms = [SECRET.encode(), SECRET.encode().hex().encode(),
             SECRET.encode("utf-16-be").hex().encode()]
    found = []
    for xref in range(1, doc.xref_length()):
        try:
            source = doc.xref_object(xref, compressed=True).encode("latin-1", "replace").lower()
        except Exception:  # a free entry of the table
            continue
        stream = (doc.xref_stream(xref) or b"") if doc.xref_is_stream(xref) else b""
        if any(f.lower() in source or f.lower() in stream.lower() for f in forms):
            found.append(xref)
    return found


def _indirect_rect(doc: pymupdf.Document, xref: int) -> None:
    rect = doc.get_new_xref()
    doc.update_object(rect, doc.xref_get_key(xref, "Rect")[1])
    doc.xref_set_key(xref, "Rect", f"{rect} 0 R")


def indirect_rect_pdf(holder: str) -> bytes:
    """One page: a line of text, a text field filled with SECRET, a Redact annotation (not
    applied) over the field; the /Rect of ``holder`` (zone or field) moved into an object
    of its own."""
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
    _indirect_rect(doc, annot.xref if holder == "zone" else widget.xref)
    data = doc.tobytes(garbage=0, deflate=True)
    doc.close()
    return data


@pytest.mark.parametrize("holder", ["zone", "field"])
def test_apply_all_removes_the_field_under_a_zone_whose_rect_is_indirect(page, tmp_path, holder, ui):
    path = tmp_path / f"rect-indirect-{holder}.pdf"
    path.write_bytes(indirect_rect_pdf(holder))
    # Precondition, read apart on the file: the /Rect is a reference, MuPDF reads the zone
    # through it and the zone covers the field that holds SECRET.
    with pymupdf.open(str(path)) as doc:
        p = doc[0]
        widgets = list(p.widgets())
        if [(w.field_name, w.field_value) for w in widgets] != [("nom", SECRET)]:
            raise RuntimeError("precondition: the field does not hold the secret")
        redacts = list(p.annots(types=[pymupdf.PDF_ANNOT_REDACT]))
        if len(redacts) != 1:
            raise RuntimeError("precondition: one Redact expected")
        xref = redacts[0].xref if holder == "zone" else widgets[0].xref
        if doc.xref_get_key(xref, "Rect")[0] != "xref":
            raise RuntimeError(f"precondition: the /Rect of the {holder} is not a reference")
        if not pymupdf.Rect(redacts[0].rect).contains(widgets[0].rect):
            raise RuntimeError(f"precondition: the zone does not cover the field: {redacts[0].rect}")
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
        assert not kept and not holders(doc), (
            f"the field under the applied zone stays in the written file: {kept}, "
            f"objects holding {SECRET!r}: {holders(doc)}")
    places = file_holders(path.read_bytes(), SECRET)
    assert not places, f"bytes of the written file still holding {SECRET!r}: {places}"

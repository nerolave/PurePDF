"""Step 06, point 10, B17 (security pass of turn 5, targeted on ``_remove_touching``): a
calculated form field (a total, listed in the calculation order /CO of the /AcroForm, as
Acrobat writes it for every field that has a calculation).

Defect: "Tout appliquer", confirmed, then "Enregistrer": the field under the zone leaves
the page and the /Fields of the form, but the /CO array of the /AcroForm still points at
it. The save keeps it, so the written file still holds its value (/V) and the appearance
stream that draws it.

Expected (point 10, and what the B08 test asks for a plain field): no object of the
written file holds the value of the field under the zone. Distinct from B08 (closed): a
field listed only in /Fields is cleaned; the one also listed in /CO is not.
"""

from __future__ import annotations

import pymupdf
from playwright.sync_api import expect

from fixtures.e06_pdfs import file_holders
from test_e06_panneau_structure import answer_dialogs, open_path, panel

SECRET = "Secret-6082"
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


def calculated_pdf() -> bytes:
    """One page: a line of text, a text field "total" filled with SECRET and listed in
    /AcroForm /CO, a Redact annotation (not applied) whose zone covers the field."""
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    page.insert_text((72, 100), "Facture", fontsize=14, fontname="helv")
    field = pymupdf.Widget()
    field.field_type = pymupdf.PDF_WIDGET_TYPE_TEXT
    field.field_name = "total"
    field.field_value = SECRET
    field.rect = FIELD
    xref = page.add_widget(field).xref
    catalog = doc.pdf_catalog()
    kind, value = doc.xref_get_key(catalog, "AcroForm")
    if kind == "xref":
        doc.xref_set_key(int(value.split()[0]), "CO", f"[{xref} 0 R]")
    else:
        doc.xref_set_key(catalog, "AcroForm/CO", f"[{xref} 0 R]")
    page.add_redact_annot(ZONE)
    data = doc.tobytes(garbage=3, deflate=True)
    doc.close()
    return data


def test_apply_all_erases_the_value_of_a_calculated_field_under_the_zone(page, tmp_path, ui):
    path = tmp_path / "facture.pdf"
    path.write_bytes(calculated_pdf())
    # Precondition, read apart on the file: the field holds SECRET, /CO lists it, the only
    # Redact zone covers it, and the scan of the objects sees SECRET.
    with pymupdf.open(str(path)) as doc:
        p = doc[0]
        widgets = list(p.widgets())
        if [(w.field_name, w.field_value) for w in widgets] != [("total", SECRET)]:
            raise RuntimeError("precondition: the field does not hold the secret")
        co = doc.xref_get_key(doc.pdf_catalog(), "AcroForm/CO")
        if co[0] != "array" or f"{widgets[0].xref} 0 R" not in co[1]:
            raise RuntimeError(f"precondition: /CO does not list the field: {co}")
        zones = [pymupdf.Rect(a.rect) for a in p.annots(types=[pymupdf.PDF_ANNOT_REDACT])]
        if len(zones) != 1 or not zones[0].contains(FIELD):
            raise RuntimeError(f"precondition: one Redact zone over the field expected: {zones}")
        if not holders(doc):
            raise RuntimeError("precondition: the scan of the objects does not see the secret")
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
        if list(doc[0].widgets()) or list(doc[0].annots()):
            raise RuntimeError("precondition: the field was not removed from the page")
        found = holders(doc)
        assert not found, ("objects of the written file still holding the value of the field: "
                           + "; ".join(doc.xref_object(x, compressed=True)[:120] for x in found))
        co = doc.xref_get_key(doc.pdf_catalog(), "AcroForm/CO")
        assert co[0] == "null" or co[1].replace(" ", "") == "[]", (
            f"/CO still lists the removed field: {co}")
    places = file_holders(path.read_bytes(), SECRET)
    assert not places, f"bytes of the written file still holding {SECRET!r}: {places}"

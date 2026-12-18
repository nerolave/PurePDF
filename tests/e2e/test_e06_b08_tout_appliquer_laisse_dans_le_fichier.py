"""Step 06, point 10 (security pass of the closing): a pending redaction over a filled
form field.

Defect: "Tout appliquer", confirmed, then "Enregistrer": the text of the page under the
zone is erased, but the form field that lies under the zone keeps its value. The
written file still shows it (``page.get_text(clip=zone)`` gives it back, the field
keeps it, its appearance stream draws it): what the user marked to erase stays in
the file, although the confirmation said "Le contenu sous ces zones sera effacé".

Expected (point 10): under each zone, ``page.get_text(clip=zone)`` no longer gives
the old text, and no object of the written file holds it any more (the field
removed or emptied, whichever the fix chooses).
"""

from __future__ import annotations

import pymupdf
from playwright.sync_api import expect

from test_e06_panneau_structure import answer_dialogs, open_path, panel

SECRET = "Secret-4521"
FIELD = pymupdf.Rect(72, 200, 272, 220)
ZONE = pymupdf.Rect(60, 190, 290, 230)


def form_pdf() -> bytes:
    """One page: a line of text, a text field filled with SECRET, a Redact annotation
    (not applied) whose zone covers the whole field."""
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    page.insert_text((72, 100), "Formulaire rempli", fontsize=14, fontname="helv")
    field = pymupdf.Widget()
    field.field_type = pymupdf.PDF_WIDGET_TYPE_TEXT
    field.field_name = "nom"
    field.field_value = SECRET
    field.rect = FIELD
    page.add_widget(field)
    page.add_redact_annot(ZONE)
    data = doc.tobytes(garbage=3, deflate=True)
    doc.close()
    return data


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
        if any(f.lower() in source or f in stream or f.lower() in stream.lower() for f in forms):
            found.append(xref)
    return found


def test_apply_all_erases_the_value_of_a_form_field_under_the_zone(page, tmp_path, ui):
    path = tmp_path / "formulaire.pdf"
    path.write_bytes(form_pdf())
    # Precondition, read apart on the file: the field holds SECRET, the only Redact
    # zone covers it, and the text under the zone gives SECRET.
    with pymupdf.open(str(path)) as doc:
        p = doc[0]
        if [(w.field_name, w.field_value) for w in p.widgets()] != [("nom", SECRET)]:
            raise RuntimeError("precondition: the field does not hold the secret")
        zones = [pymupdf.Rect(a.rect) for a in p.annots(types=[pymupdf.PDF_ANNOT_REDACT])]
        if len(zones) != 1 or not zones[0].contains(FIELD):
            raise RuntimeError(f"precondition: one Redact zone over the field expected: {zones}")
        if SECRET not in p.get_text(clip=ZONE):
            raise RuntimeError("precondition: the text under the zone does not give the secret")
        if not holders(doc):
            raise RuntimeError("precondition: the scan of the objects does not see the secret")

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
        assert SECRET not in doc[0].get_text(clip=ZONE), (
            "the value of the field under the zone is still on the page: "
            f"{doc[0].get_text(clip=ZONE)!r}")
        assert not holders(doc), f"objects of the written file still holding {SECRET!r}: {holders(doc)}"

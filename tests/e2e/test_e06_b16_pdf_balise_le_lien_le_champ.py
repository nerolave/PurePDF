"""Step 06, point 10, B16 (security pass of turn 5, targeted on ``_remove_touching``): a
tagged PDF (structure tree, as Word or LibreOffice export with their default settings).

Defect: "Tout appliquer", confirmed, then "Enregistrer": the link, the form field and the
note that touch the zone leave the /Annots of the page, but the structure tree of the
document still points at each of them (an /OBJR entry, the way a tagged PDF marks every
link, field and annotation). The garbage collection of the save keeps them, so the
written file still holds the address of the link, the value of the field (and its
appearance stream) and the text of the note, all three in plain form.

Expected (point 10 and the rule of ``apply_redactions``: nothing that touches an applied
zone stays; a removed object is emptied, not only detached): no object of the written
file holds the content of a removed object; here neither the objects read by PyMuPDF
nor the bytes of the file (streams inflated) hold SECRET. The same for the satellites of
a removed object: the parent field of a removed widget, the reply (/IRT) to a removed
note, the embedded file of a removed attachment. Ctrl+Z before saving gives every
object back as it was.
"""

from __future__ import annotations

import pymupdf
import pytest
from playwright.sync_api import expect

from app.engine import document
from fixtures.e06_pdfs import file_holders
from test_e06_panneau_structure import answer_dialogs, open_path, panel, undo_key

SECRET = "Secret-7319"
OBJECT = pymupdf.Rect(72, 200, 272, 220)
ZONE = pymupdf.Rect(60, 190, 290, 230)
KINDS = ["link", "field", "note", "kid", "reply", "attachment"]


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


def _field(page: pymupdf.Page, value: str) -> int:
    field = pymupdf.Widget()
    field.field_type = pymupdf.PDF_WIDGET_TYPE_TEXT
    field.field_name = "nom"
    field.field_value = value
    field.rect = OBJECT
    return page.add_widget(field).xref


def tagged_pdf(kind: str) -> bytes:
    """One page: a line of text out of the zone, one object that holds SECRET and is
    removed by the zone, referenced by the structure tree (/OBJR), and a Redact
    annotation (not applied) over the zone.

    * link, field, note: the object lies in the zone.
    * kid: a widget in the zone, kid of a parent field that holds the value (/V).
    * reply: a note in the zone and its reply (/IRT) out of the zone, the reply holding
      SECRET and pointed at by the tree.
    * attachment: a file attachment annotation whose embedded file holds SECRET.
    """
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    page.insert_text((72, 100), "Document balisé", fontsize=14, fontname="helv")
    role = "Annot"
    if kind == "link":
        page.insert_link({"kind": pymupdf.LINK_URI, "from": OBJECT,
                          "uri": f"mailto:{SECRET}@exemple.invalid"})
        xref = [x for x, k, _i in page.annot_xrefs() if k == pymupdf.PDF_ANNOT_LINK][0]
        role = "Link"
    elif kind == "field":
        xref = _field(page, SECRET)
        role = "Form"
    elif kind == "kid":
        xref = _field(page, SECRET)
        parent = doc.get_new_xref()
        doc.update_object(parent, f"<< /FT /Tx /T (nom) /V ({SECRET}) /Kids [ {xref} 0 R ] >>")
        for key in ("FT", "T", "V"):
            doc.xref_set_key(xref, key, "null")
        doc.xref_set_key(xref, "Parent", f"{parent} 0 R")
        doc.xref_set_key(doc.pdf_catalog(), "AcroForm/Fields", f"[ {parent} 0 R ]")
        role = "Form"
    elif kind == "note":
        xref = page.add_text_annot((OBJECT.x0 + 20, OBJECT.y0 + 4), SECRET).xref
    elif kind == "reply":
        note = page.add_text_annot((OBJECT.x0 + 20, OBJECT.y0 + 4), "Question")
        xref = page.add_text_annot((400, 600), SECRET).xref
        doc.xref_set_key(xref, "IRT", f"{note.xref} 0 R")
    else:
        xref = page.add_file_annot((OBJECT.x0 + 20, OBJECT.y0 + 4), (SECRET * 4).encode(),
                                   "piece.txt", desc="pièce jointe").xref
    tree = doc.get_new_xref()
    doc.update_object(tree, f"<< /Type /StructTreeRoot /K [ << /Type /StructElem /S /{role} "
                            f"/K [ << /Type /OBJR /Obj {xref} 0 R >> ] >> ] >>")
    catalog = doc.pdf_catalog()
    doc.xref_set_key(catalog, "StructTreeRoot", f"{tree} 0 R")
    doc.xref_set_key(catalog, "MarkInfo", "<< /Marked true >>")
    page.add_redact_annot(ZONE)
    data = doc.tobytes(garbage=3, deflate=True)
    doc.close()
    return data


def check_precondition(path) -> None:
    """The tree points at an object of the file, the zone removes it (it or its parent
    annotation lies in the only zone), and both scans see SECRET."""
    with pymupdf.open(str(path)) as doc:
        p = doc[0]
        zones = [pymupdf.Rect(a.rect) for a in p.annots(types=[pymupdf.PDF_ANNOT_REDACT])]
        if len(zones) != 1 or not zones[0].contains(OBJECT):
            raise RuntimeError(f"precondition: one Redact zone over the object expected: {zones}")
        rects = {a.xref: a.rect for a in p.annots()} | {w.xref: w.rect for w in p.widgets()}
        inside = [x for x, k, _i in p.annot_xrefs() if k not in (
            pymupdf.PDF_ANNOT_REDACT, pymupdf.PDF_ANNOT_POPUP)
            and zones[0].intersects(rects.get(x, OBJECT))]
        if len(inside) != 1:
            raise RuntimeError(f"precondition: one object in the zone expected: {inside}")
        tree = doc.xref_get_key(doc.pdf_catalog(), "StructTreeRoot")
        if tree[0] != "xref" or "/OBJR" not in doc.xref_object(int(tree[1].split()[0])):
            raise RuntimeError(f"precondition: the structure tree points at no object: {tree}")
        if not holders(doc):
            raise RuntimeError("precondition: the scan of the objects does not see the secret")
    if not file_holders(path.read_bytes(), SECRET):
        raise RuntimeError("precondition: the scan of the bytes does not see the secret")


def apply_all(page) -> None:
    seen = answer_dialogs(page, accept=True)
    panel(page).get_by_role("button", name="Tout appliquer").click()
    expect(panel(page)).to_contain_text("Aucun caviardage en attente.")
    if len(seen) != 1 or "sera effacé" not in seen[0]:
        raise RuntimeError(f"precondition: one confirmation of the erasing expected: {seen}")


@pytest.mark.parametrize("kind", KINDS)
def test_apply_all_leaves_no_content_of_a_removed_object_in_a_tagged_pdf(page, tmp_path, kind, ui):
    path = tmp_path / f"balise-{kind}.pdf"
    path.write_bytes(tagged_pdf(kind))
    check_precondition(path)

    open_path(page, path, ui=ui)
    apply_all(page)
    page.locator("#btn-save-menu").click()
    page.locator("#btn-save").click()
    expect(page.locator(".message.success").last).to_contain_text("Document enregistré")

    with pymupdf.open(str(path)) as doc:
        left = [(x, k) for x, k, _i in doc[0].annot_xrefs()]
        if left:
            raise RuntimeError(f"precondition: the object was not removed from the page: {left}")
        found = holders(doc)
        assert not found, ("objects of the written file still holding the content of the removed "
                           f"{kind}: " + "; ".join(doc.xref_object(x, compressed=True)[:120] for x in found))
        assert "Document balisé" in doc[0].get_text(), "the text out of the zone is gone"
    places = file_holders(path.read_bytes(), SECRET)
    assert not places, f"bytes of the written file still holding {SECRET!r}: {places}"


def _objects(doc: pymupdf.Document) -> list[str]:
    return [doc.xref_object(x, compressed=True) for x in range(1, doc.xref_length())]


@pytest.mark.parametrize("kind", KINDS)
def test_ctrl_z_gives_back_every_object_of_the_tagged_pdf(page, tmp_path, kind, ui):
    path = tmp_path / f"balise-annuler-{kind}.pdf"
    path.write_bytes(tagged_pdf(kind))
    check_precondition(path)

    open_path(page, path, ui=ui)
    with document.locked() as doc:
        before = _objects(doc)
    apply_all(page)
    with document.locked() as doc:
        if doc[0].annot_xrefs():
            raise RuntimeError("precondition: the zone was applied without its rule")
    undo_key(page, "Control+z")
    expect(panel(page)).not_to_contain_text("Aucun caviardage en attente.")
    with document.locked() as doc:
        assert _objects(doc) == before, "Ctrl+Z did not give every object back"
        assert holders(doc)

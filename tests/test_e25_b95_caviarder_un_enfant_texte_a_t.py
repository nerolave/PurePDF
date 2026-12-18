"""Step 25, security pass of tour 3: redacting a kid of empty /T leaves the value of its field
in the saved file, shown by the other kid on page 2.

Defect: the text field « nom » (/FT/Tx, /V the value) has two kids, page 1 and page 2, each
with ``/Parent`` the field and an empty partial name ``/T()``. MuPDF reads both as the widgets
of « nom » showing its value. A zone over the kid of page 1 removes that kid, but
``overlay.field_xrefs`` (``_members`` of ``app/engine/overlay.py``) takes a kid that carries a
/T for a field alone, and since B85 of tour 3 (early return of ``_flat_siblings``) a common
/Parent no longer joins kids of empty name: neither the field dictionary nor the kid of page 2
lose anything (``_forget_value`` of ``app/engine/structure.py``). The saved file keeps the
value on the field, and page 2 shows it. Already so at 4b0af17 and at 073393d: the variant of
B43 (06/B24) with kids of empty /T was never covered, it is not a regression of tour 3.

Expected (rule 3 of recipe 25): redacting a zone that covers a widget of a field erases the
value of that field everywhere, on all its widgets and all the pages; the saved file keeps it
nowhere.
"""

from __future__ import annotations

import pymupdf

from app.engine import document, structure

SECRET = "Secret-T-4412"
ZONE = pymupdf.Rect(90, 110, 310, 150)  # page 1, over the kid at [100 700 300 720] of the file


class PreconditionError(Exception):
    """The decor of the test is not the one it needs."""


def _form() -> bytes:
    doc = pymupdf.open()
    doc.new_page(width=595, height=842)
    doc.new_page(width=595, height=842)
    parent = doc.get_new_xref()
    kids = []
    for n in (0, 1):
        page = doc.page_xref(n)
        x = doc.get_new_xref()
        doc.update_object(x, f"<</Type/Annot/Subtype/Widget/Rect[100 700 300 720]/P {page} 0 R"
                             f"/F 4/Parent {parent} 0 R/T()/DA(/Helv 12 Tf 0 g)>>")
        doc.xref_set_key(page, "Annots", f"[{x} 0 R]")
        kids.append(x)
    doc.update_object(parent, f"<</FT/Tx/T(nom)/V({SECRET})/Kids[{kids[0]} 0 R {kids[1]} 0 R]>>")
    doc.xref_set_key(doc.pdf_catalog(), "AcroForm",
                     f"<</Fields[{parent} 0 R]/DA(/Helv 0 Tf 0 g)/DR<</Font<</Helv<</Type/Font"
                     "/Subtype/Type1/BaseFont/Helvetica>>>>>>>>")
    data = doc.tobytes()
    doc.close()
    doc = pymupdf.open(stream=data)
    doc[0].add_redact_annot(ZONE)
    data = doc.tobytes()
    doc.close()
    return data


def _everything(doc: pymupdf.Document) -> str:
    parts = []
    for xref in range(1, doc.xref_length()):
        parts.append(doc.xref_object(xref, compressed=True))
        if doc.xref_is_stream(xref):
            parts.append((doc.xref_stream(xref) or b"").decode("latin-1"))
    return "\n".join(parts)


def test_redacting_a_kid_of_empty_name_erases_the_value_of_its_field(tmp_path):
    document.open_bytes(_form(), name="formulaire.pdf", discard=True)
    with document.locked() as doc:
        read = [[(w.field_name, w.field_value) for w in page.widgets()] for page in doc]
        covered = [w.rect.intersects(ZONE) for w in doc[0].widgets()]
        zones = [len(list(page.annots(types=[pymupdf.PDF_ANNOT_REDACT]))) for page in doc]
        if read != [[("nom", SECRET)], [("nom", SECRET)]] or covered != [True] or zones != [1, 0]:
            raise PreconditionError(f"the two kids are not the widgets of « nom », the zone on"
                                    f" page 1 alone: {read} {covered} {zones}")
    structure.apply_redactions(0, document.info()["revision"])
    target = tmp_path / "caviarde.pdf"
    document.save(str(target))
    out = pymupdf.open(target)
    if out[0].widgets() and list(out[0].widgets()):
        raise PreconditionError("the redaction did not remove the kid of page 1")
    page2 = [(w.field_name, w.field_value) for w in out[1].widgets()]
    everything = _everything(out)
    out.close()
    assert SECRET not in everything, \
        f"the value of the redacted field « nom » is still in the saved file (page 2 reads {page2})"

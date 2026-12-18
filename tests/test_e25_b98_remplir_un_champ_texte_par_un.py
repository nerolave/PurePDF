"""Step 25, security pass of tour 4: filling a text field through a kid of empty /T writes the
value on that kid only; its other widget, page 2, keeps the former value.

Defect: the text field « nom » (/FT/Tx, /T(nom), /V(Ancien)) has two kids, page 1 and page 2,
each with ``/Parent`` the field and an empty partial name ``/T()`` (structure of B95). MuPDF
reads both as the widgets of « nom » showing « Ancien », and since tour 4 the app takes them
for one field (``_field_of`` of ``app/engine/overlay.py``: a kid of empty /T belongs to the
named field above it). ``set_field`` clears the /V of the kids, then ``widget.update`` lets
MuPDF write the value on the first object of the chain that has a /T key, the kid itself:
the kid of page 1 gets /V(Nouveau), the field keeps /V(Ancien), and the kid of page 2 still
shows « Ancien », in the document and in the saved file. Already so at 4b0af17 and at
caf0d79: the fill was never covered for this structure.

Expected (rule of step 08, B56 and the rule of tour 4): a field has one value; filling it
through any of its widgets shows the new value on all of them, on every page.
"""

from __future__ import annotations

import pymupdf

from app.engine import document, overlay


class PreconditionError(Exception):
    """The decor of the test is not the one it needs."""


def _form() -> tuple[bytes, list[int]]:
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
    doc.update_object(parent, f"<</FT/Tx/T(nom)/V(Ancien)/Kids[{kids[0]} 0 R {kids[1]} 0 R]>>")
    doc.xref_set_key(doc.pdf_catalog(), "AcroForm",
                     f"<</Fields[{parent} 0 R]/DA(/Helv 0 Tf 0 g)/DR<</Font<</Helv<</Type/Font"
                     "/Subtype/Type1/BaseFont/Helvetica>>>>>>>>")
    data = doc.tobytes()
    doc.close()
    return data, kids


def test_filling_a_kid_of_empty_name_shows_the_value_on_the_other_kid(tmp_path):
    data, kids = _form()
    document.open_bytes(data, name="formulaire.pdf", discard=True)
    with document.locked() as doc:
        read = [[(w.xref, w.field_name, w.field_value) for w in page.widgets()] for page in doc]
        if read != [[(kids[0], "nom", "Ancien")], [(kids[1], "nom", "Ancien")]]:
            raise PreconditionError(f"the two kids are not the widgets of « nom »: {read}")
    document.apply("set_field", lambda d: overlay.set_field(d, page=0, xref=kids[0], value="Nouveau"))
    with document.locked() as doc:
        first = [(w.field_name, w.field_value) for w in doc[0].widgets()]
        if first != [("nom", "Nouveau")]:
            raise PreconditionError(f"the kid of page 1 was not filled: {first}")
    target = tmp_path / "rempli.pdf"
    document.save(str(target))
    out = pymupdf.open(target)
    shown = [[(w.field_name, w.field_value) for w in page.widgets()] for page in out]
    out.close()
    assert shown == [[("nom", "Nouveau")], [("nom", "Nouveau")]], \
        f"the field « nom » shows two values after the fill: {shown}"

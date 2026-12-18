"""Step 25, security pass of tour 3: radio buttons whose kids carry an empty /T under a named
parent are no longer one field since B85; ticking one leaves the other ticked.

Defect: the radio field « choix » (/FT/Btn, radio flag, /V /a) has two kids, each with
``/Parent`` the field and an empty partial name ``/T()``. MuPDF reads the full name of both
as « choix » (an empty partial name adds nothing), the app lists them as the two buttons of
one group, and 4b0af17 (main) and 073393d (tour 2) kept them one field: ticking « b » turned
« a » off. Since the early return of ``_flat_siblings`` (B85 of tour 3,
``app/engine/overlay.py``), a widget of empty /T has no sibling at all, and ``_tree_widgets``
leaves out a kid that carries a /T: the kid is a field alone. Ticking « b » writes /V /b on
the kid « b » only; the kid « a » keeps /AS /a and the parent /V /a: two buttons of one group
are drawn ticked, and the value of the group read back is still « a ».

Expected (rule of step 08 and of B59 to B64, docstring of ``_flat_siblings``: « only a
common /Parent joins it to others »): the kids of one radio field are one group; ticking
« b » shows « a » off.
"""

from __future__ import annotations

import pymupdf

from app.engine import document, overlay


class PreconditionError(Exception):
    """The decor of the test is not the one it needs."""


def _appearance(doc: pymupdf.Document, state: str) -> str:
    on = doc.get_new_xref()
    doc.update_object(on, "<</Type/XObject/Subtype/Form/BBox[0 0 16 16]>>")
    doc.update_stream(on, b"0 0 0 rg 4 4 8 8 re f")
    off = doc.get_new_xref()
    doc.update_object(off, "<</Type/XObject/Subtype/Form/BBox[0 0 16 16]>>")
    doc.update_stream(off, b"")
    return f"/AP<</N<</{state} {on} 0 R/Off {off} 0 R>>>>"


def _radio_group() -> tuple[bytes, list[int]]:
    """One page, the radio field « choix » and its two kids « a » (ticked) and « b », each kid
    with an empty /T."""
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    parent = doc.get_new_xref()
    kids = []
    for state, y, shown in (("a", 700, "a"), ("b", 650, "Off")):
        x = doc.get_new_xref()
        doc.update_object(x, f"<</Type/Annot/Subtype/Widget/Rect[100 {y} 116 {y + 16}]"
                             f"/P {page.xref} 0 R/F 4/Parent {parent} 0 R/T()/AS/{shown}"
                             f"{_appearance(doc, state)}>>")
        kids.append(x)
    doc.update_object(parent, f"<</FT/Btn/Ff 49152/T(choix)/V/a/Kids[{kids[0]} 0 R {kids[1]} 0 R]>>")
    doc.xref_set_key(page.xref, "Annots", f"[{kids[0]} 0 R {kids[1]} 0 R]")
    doc.xref_set_key(doc.pdf_catalog(), "AcroForm", f"<</Fields[{parent} 0 R]>>")
    data = doc.tobytes()
    doc.close()
    return data, kids


def test_ticking_one_kid_of_empty_name_turns_the_other_kid_off():
    data, (kid_a, kid_b) = _radio_group()
    document.open_bytes(data, name="radio.pdf", discard=True)
    with document.locked() as doc:
        names = sorted((w.xref, w.field_name, w.field_type_string) for w in doc[0].widgets())
        if names != [(kid_a, "choix", "RadioButton"), (kid_b, "choix", "RadioButton")]:
            raise PreconditionError(f"the two kids are not read as the buttons of « choix »: {names}")
        if doc.xref_get_key(kid_a, "AS") != ("name", "/a"):
            raise PreconditionError(f"« a » is not ticked at the start: {doc.xref_get_key(kid_a, 'AS')}")
        overlay.set_field(doc, 0, kid_b, True)
        if doc.xref_get_key(kid_b, "AS") != ("name", "/b"):
            raise PreconditionError(f"« b » was not ticked: {doc.xref_get_key(kid_b, 'AS')}")
        shown_a = doc.xref_get_key(kid_a, "AS")
    assert shown_a == ("name", "/Off"), \
        f"ticking « b » left « a » ticked ({shown_a}): two buttons of the group « choix » are on"

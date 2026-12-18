"""Step 25, B99 (security pass of tour 4): ticking a radio button whose kids go through a
middle node of empty /T leaves the former choice on that node.

Defect: the radio field « choix » (/FT/Btn, radio, /T(choix)) has one kid P1, a node with an
empty partial name ``/T()`` and ``/V /a``; P1 has the two buttons « a » (ticked) and « b »,
without /T. Since tour 4 the field of the buttons is « choix » (``_field_of`` of
``app/engine/overlay.py``), and ``_write_checkbox`` writes ``/V /b`` on it and clears the /V
of the buttons, but not that of P1: each button, reading its value up its /Parent chain as
the PDF specification says (an inheritable /V), finds ``/a`` on P1 first. The app reads /AS
and shows « b », a reader that reads the inherited /V shows the former choice.

Expected (one value per field, rule of storage of tour 5): ticking « b » leaves the value
/b only, on the field object; every button reads /b up its chain, in the saved file too.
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


def _form() -> tuple[bytes, list[int], int, int]:
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    middle = doc.get_new_xref()
    field = doc.get_new_xref()
    kids = []
    for state, y, shown in (("a", 700, "a"), ("b", 650, "Off")):
        x = doc.get_new_xref()
        doc.update_object(x, f"<</Type/Annot/Subtype/Widget/Rect[100 {y} 116 {y + 16}]"
                             f"/P {page.xref} 0 R/F 4/Parent {middle} 0 R/AS/{shown}"
                             f"{_appearance(doc, state)}>>")
        kids.append(x)
    doc.update_object(middle, f"<</T()/V/a/Parent {field} 0 R/Kids[{kids[0]} 0 R {kids[1]} 0 R]>>")
    doc.update_object(field, f"<</FT/Btn/Ff 49152/T(choix)/Kids[{middle} 0 R]>>")
    doc.xref_set_key(page.xref, "Annots", f"[{kids[0]} 0 R {kids[1]} 0 R]")
    doc.xref_set_key(doc.pdf_catalog(), "AcroForm", f"<</Fields[{field} 0 R]>>")
    data = doc.tobytes()
    doc.close()
    return data, kids, middle, field


def _inherited(doc: pymupdf.Document, xref: int) -> str:
    """The /V a reader finds for ``xref``: its own, else the first up its /Parent chain."""
    for _ in range(32):
        kind, value = doc.xref_get_key(xref, "V")
        if kind != "null":
            return value
        kind, parent = doc.xref_get_key(xref, "Parent")
        if kind != "xref":
            return "null"
        xref = int(parent.split()[0])
    return "loop"


def test_ticking_a_radio_button_under_a_middle_node_of_empty_name_leaves_one_value(tmp_path):
    data, kids, middle, field = _form()
    document.open_bytes(data, name="radio.pdf", discard=True)
    with document.locked() as doc:
        read = [(w.xref, w.field_name, w.field_value) for w in doc[0].widgets()]
        inherited = [_inherited(doc, k) for k in kids]
        if [r[1] for r in read] != ["choix", "choix"] or inherited != ["/a", "/a"]:
            raise PreconditionError(f"the two buttons are not those of « choix » at /a: {read} {inherited}")
    document.apply("set_field", lambda d: overlay.set_field(d, page=0, xref=kids[1], value=True))
    target = tmp_path / "coche.pdf"
    document.save(str(target))
    out = pymupdf.open(target)
    shown = [(w.field_name, w.field_value) for w in out[0].widgets()]
    inherited = [_inherited(out, k) for k in kids]
    values = {"middle": out.xref_get_key(middle, "V")[1], "field": out.xref_get_key(field, "V")[1]}
    out.close()
    assert inherited == ["/b", "/b"] and values == {"middle": "null", "field": "/b"}, \
        f"« choix » keeps two values in the saved file: inherited {inherited}, {values}, shown {shown}"

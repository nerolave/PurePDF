"""PDF of the tests of lot M2 of step 25: forms built object by object.

Each builder returns the bytes of a small PDF whose fields are written by hand,
so that the structure a defect needs (a kid with its own /V, a kid out of every
/Annots, a /Parent loop...) is exactly the one described.
"""

from __future__ import annotations

import pymupdf

FORM = ("<</Fields[{fields}]/DA(/Helv 0 Tf 0 g)"
        "/DR<</Font<</Helv<</Type/Font/Subtype/Type1/BaseFont/Helvetica/Encoding/WinAnsiEncoding>>>>>>>>")


def _states(doc: pymupdf.Document, on: str) -> str:
    """The /AP of a button whose on state is ``on``: a black square, or nothing for Off."""
    shown = doc.get_new_xref()
    doc.update_object(shown, "<</Type/XObject/Subtype/Form/BBox[0 0 16 16]>>")
    doc.update_stream(shown, b"0 0 0 rg 4 4 8 8 re f")
    off = doc.get_new_xref()
    doc.update_object(off, "<</Type/XObject/Subtype/Form/BBox[0 0 16 16]>>")
    doc.update_stream(off, b"")
    return f"/AP<</N<</{on} {shown} 0 R/Off {off} 0 R>>>>"


def _rect(i: int, y: int = 700) -> str:
    return f"/Rect[{50 + 40 * i} {y} {66 + 40 * i} {y + 16}]"


def _finish(doc: pymupdf.Document, annots: dict, fields: list) -> bytes:
    for page_no, xrefs in annots.items():
        doc.xref_set_key(doc[page_no].xref, "Annots", "[" + " ".join(f"{x} 0 R" for x in xrefs) + "]")
    doc.xref_set_key(doc.pdf_catalog(), "AcroForm", FORM.format(fields=" ".join(f"{x} 0 R" for x in fields)))
    data = doc.tobytes()
    doc.close()
    return data


def buttons(head: str, kids: list[tuple[str, str, str]], outside: int = -1) -> bytes:
    """One button field ``head`` (its dictionary without /Kids) with one widget per
    ``(state, AS, extra keys)`` of ``kids``, all on page 0 but the one at index
    ``outside``, left out of every /Annots."""
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    parent = doc.get_new_xref()
    xrefs = []
    for i, (state, shown, extra) in enumerate(kids):
        x = doc.get_new_xref()
        doc.update_object(x, f"<</Type/Annot/Subtype/Widget{_rect(i)}/P {page.xref} 0 R/F 4"
                             f"/Parent {parent} 0 R/AS/{shown}{extra}{_states(doc, state)}>>")
        xrefs.append(x)
    doc.update_object(parent, f"<<{head}/Kids[{' '.join(f'{x} 0 R' for x in xrefs)}]>>")
    shown_xrefs = [x for i, x in enumerate(xrefs) if i != outside]
    return _finish(doc, {0: shown_xrefs}, [parent])


def flat_radios(name: str, kids: list[tuple[str, bool, int]]) -> bytes:
    """Radio widgets each with /T ``name`` and no parent (a flat group): one per
    ``(state, chosen, Ff)``, every one in /AcroForm/Fields."""
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    xrefs = []
    for i, (state, chosen, flags) in enumerate(kids):
        mark = f"/{state}" if chosen else "/Off"
        x = doc.get_new_xref()
        doc.update_object(x, f"<</Type/Annot/Subtype/Widget{_rect(i)}/P {page.xref} 0 R/F 4"
                             f"/FT/Btn/Ff {flags}/T({name})/V{mark}/AS{mark}{_states(doc, state)}>>")
        xrefs.append(x)
    return _finish(doc, {0: xrefs}, xrefs)


def twin_radio_fields() -> bytes:
    """Two radio fields of the same full name « D » (two parents /T(D) in /Fields),
    each of two buttons, the first button of each chosen (d1, then d2)."""
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    parents, annots = [], []
    for f, on in enumerate(("d1", "d2")):
        parent = doc.get_new_xref()
        kids = []
        for i, state in enumerate((on, on + "b")):
            shown = state if i == 0 else "Off"
            x = doc.get_new_xref()
            doc.update_object(x, f"<</Type/Annot/Subtype/Widget{_rect(2 * f + i)}/P {page.xref} 0 R/F 4"
                                 f"/Parent {parent} 0 R/AS/{shown}{_states(doc, state)}>>")
            kids.append(x)
        doc.update_object(parent, f"<</FT/Btn/Ff 49152/T(D)/V/{on}/Kids[{kids[0]} 0 R {kids[1]} 0 R]>>")
        parents.append(parent)
        annots += kids
    return _finish(doc, {0: annots}, parents)


def text_two_pages(value: str, own_values: bool, zone_widget: bool = False) -> bytes:
    """Text field « nom » of value ``value`` with one widget on page 0 and one on
    page 1; ``own_values``: each widget carries its own /V too (a structure no
    writer makes). The widget of page 0 stands at [100 700 300 720]."""
    doc = pymupdf.open()
    doc.new_page(width=595, height=842)
    doc.new_page(width=595, height=842)
    pages = [doc.page_xref(0), doc.page_xref(1)]
    parent = doc.get_new_xref()
    kids = []
    own = f"/V({value})" if own_values else ""
    for n, page in enumerate(pages):
        x = doc.get_new_xref()
        y = 700 if n == 0 else 400
        doc.update_object(x, f"<</Type/Annot/Subtype/Widget/Rect[100 {y} 300 {y + 20}]/P {page} 0 R"
                             f"/F 4/Parent {parent} 0 R{own}>>")
        kids.append(x)
    doc.update_object(parent, f"<</FT/Tx/T(nom)/V({value})/DA(/Helv 12 Tf 0 g)"
                              f"/Kids[{kids[0]} 0 R {kids[1]} 0 R]>>")
    for n in (0, 1):
        doc.xref_set_key(pages[n], "Annots", f"[{kids[n]} 0 R]")
    doc.xref_set_key(doc.pdf_catalog(), "AcroForm", FORM.format(fields=f"{parent} 0 R"))
    # MuPDF writes the appearance of each widget, the value drawn in it, as a viewer would
    doc.need_appearances(True)
    for page in doc:
        for widget in page.widgets():
            widget.update()
    doc.need_appearances(False)
    data = doc.tobytes()
    doc.close()
    return data


def large_form(pages: int = 150, texts: int = 20, radios: int = 3) -> bytes:
    """``pages`` pages, each with ``texts`` text fields and one radio field of
    ``radios`` buttons (a parent and its kids), the first button chosen."""
    doc = pymupdf.open()
    fields = []
    annots: dict = {}
    for n in range(pages):
        page = doc.new_page(width=595, height=842)
        mine = []
        for i in range(texts):
            x = doc.get_new_xref()
            doc.update_object(x, f"<</Type/Annot/Subtype/Widget/Rect[50 {800 - 30 * i} 250 {820 - 30 * i}]"
                                 f"/P {page.xref} 0 R/F 4/FT/Tx/T(t{n}_{i})/V(v)/DA(/Helv 10 Tf 0 g)>>")
            mine.append(x)
            fields.append(x)
        parent = doc.get_new_xref()
        kids = []
        for i in range(radios):
            state = f"r{i}"
            x = doc.get_new_xref()
            doc.update_object(x, f"<</Type/Annot/Subtype/Widget{_rect(i, 100)}/P {page.xref} 0 R/F 4"
                                 f"/Parent {parent} 0 R/AS/{state if i == 0 else 'Off'}{_states(doc, state)}>>")
            kids.append(x)
        doc.update_object(parent, f"<</FT/Btn/Ff 49152/T(r{n})/V/r0/Kids[{' '.join(f'{k} 0 R' for k in kids)}]>>")
        fields.append(parent)
        annots[n] = mine + kids
    return _finish(doc, annots, fields)


def cyclic_parent() -> bytes:
    """Radio /T(R) on page 0 (its own field, in /Fields); on page 1 a radio widget
    without /T whose /Parent points to itself."""
    doc = pymupdf.open()
    doc.new_page(width=595, height=842)
    doc.new_page(width=595, height=842)
    first, second = doc[0], doc[1]
    r = doc.get_new_xref()
    doc.update_object(r, f"<</Type/Annot/Subtype/Widget{_rect(0)}/P {first.xref} 0 R/F 4"
                         f"/FT/Btn/Ff 49152/T(R)/V/Off/AS/Off{_states(doc, 'A')}>>")
    loop = doc.get_new_xref()
    doc.update_object(loop, f"<</Type/Annot/Subtype/Widget{_rect(0)}/P {second.xref} 0 R/F 4"
                            f"/FT/Btn/Ff 49152/Parent {loop} 0 R/AS/Off{_states(doc, 'B')}>>")
    return _finish(doc, {0: [r], 1: [loop]}, [r])


# ---- what the tests do with them --------------------------------------------------

def fields() -> list[dict]:
    """The fields the page reads, by GET /api/overlay/fields."""
    from app.routes import overlay as routes
    return routes.fields()["fields"]


def write_field(page: int, xref: int, value) -> dict:
    """POST /api/overlay/field as the page sends it, with the token of the open document."""
    from app.routes import overlay as routes
    token = routes.fields()["doc_token"]
    return routes.set_field({"page": page, "xref": xref, "value": value, "doc_token": token})


def saved(tmp_path, name: str = "out.pdf") -> pymupdf.Document:
    """The open document saved by « Enregistrer sous », read back from the file."""
    from app.engine import document
    target = tmp_path / name
    document.save(str(target))
    return pymupdf.open(target)


def marks(doc: pymupdf.Document, xrefs: list[int]) -> list[str]:
    """The /AS of each widget ``xrefs`` in ``doc``."""
    return [doc.xref_get_key(x, "AS")[1] for x in xrefs]


def field_kids(doc: pymupdf.Document) -> list[list[int]]:
    """For each field of /AcroForm/Fields, the xrefs of its /Kids (in or out of /Annots)."""
    import re
    refs = re.compile(r"(\d+) 0 R")
    fields_ = [int(x) for x in refs.findall(doc.xref_get_key(doc.pdf_catalog(), "AcroForm/Fields")[1])]
    return [[int(x) for x in refs.findall(doc.xref_get_key(f, "Kids")[1])] for f in fields_]

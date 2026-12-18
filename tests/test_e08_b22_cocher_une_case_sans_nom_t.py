"""Step 08, point 22: ticking a check box without /T ticks every other anonymous box.

Defect (regression of 6a6a50a, B19): ``_group`` of ``app/engine/overlay.py`` joined
the widgets by ``field_name or ""``, so every check box (or radio) widget of the
document without a name formed one group: ticking one wrote /V and /AS on to all.
Reproduction: one page, two /FT/Btn widgets without /T nor /Parent, each in
/AcroForm/Fields, /AS/Off, on state /Oui; ``set_field(doc, 0, first, True)``; both
read /AS/Oui.

Category closed: a widget whose full field name is empty shares a group only with
the widgets of its own field dictionary (itself, or the /Kids of its anonymous
parent), never with another anonymous widget; only the touched widget, or its
field, changes. Reading: two anonymous boxes, one ticked, read one ticked.
"""

from __future__ import annotations

import pymupdf

from app.engine import overlay


def _appearance(doc: pymupdf.Document, state: str) -> str:
    on = doc.get_new_xref()
    doc.update_object(on, "<</Type/XObject/Subtype/Form/BBox[0 0 16 16]>>")
    doc.update_stream(on, b"0 0 0 rg 4 4 8 8 re f")
    off = doc.get_new_xref()
    doc.update_object(off, "<</Type/XObject/Subtype/Form/BBox[0 0 16 16]>>")
    doc.update_stream(off, b"")
    return f"/AP<</N<</{state} {on} 0 R/Off {off} 0 R>>>>"


def _reopen(doc: pymupdf.Document) -> pymupdf.Document:
    return pymupdf.open("pdf", doc.tobytes())


def _anonymous_boxes(marks=("Off", "Off"), ff: str = "") -> tuple[pymupdf.Document, list[int]]:
    """Widgets without /T nor /Parent, each one a field of /AcroForm/Fields."""
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    xrefs = []
    for i, mark in enumerate(marks):
        ap = _appearance(doc, "Oui")
        x = doc.get_new_xref()
        value = f"/V/{mark}" if mark != "Off" else ""
        doc.update_object(x, f"<</Type/Annot/Subtype/Widget/FT/Btn{ff}/Rect[{50 + 60 * i} 700 "
                             f"{66 + 60 * i} 716]/P {page.xref} 0 R/F 4/AS/{mark}{value}{ap}>>")
        xrefs.append(x)
    doc.xref_set_key(page.xref, "Annots", "[" + " ".join(f"{x} 0 R" for x in xrefs) + "]")
    doc.xref_set_key(doc.pdf_catalog(), "AcroForm",
                     "<</Fields[" + " ".join(f"{x} 0 R" for x in xrefs) + "]>>")
    return _reopen(doc), xrefs


def _anonymous_parents(states=(("A", "B"), ("A", "B"))) -> tuple[pymupdf.Document, list[list[int]]]:
    """Radio fields without /T, each a parent of its own kids; nothing chosen."""
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    parents, kids, annots = [], [], []
    for g, group in enumerate(states):
        parent = doc.get_new_xref()
        mine = []
        for i, state in enumerate(group):
            ap = _appearance(doc, state)
            x = doc.get_new_xref()
            doc.update_object(x, f"<</Type/Annot/Subtype/Widget/Parent {parent} 0 R/Rect[{50 + 60 * i} "
                                 f"{700 - 60 * g} {66 + 60 * i} {716 - 60 * g}]/P {page.xref} 0 R/F 4"
                                 f"/AS/Off{ap}>>")
            mine.append(x)
        doc.update_object(parent, "<</FT/Btn/Ff 49152/Kids[" + " ".join(f"{x} 0 R" for x in mine) + "]>>")
        parents.append(parent)
        kids.append(mine)
        annots.extend(mine)
    doc.xref_set_key(page.xref, "Annots", "[" + " ".join(f"{x} 0 R" for x in annots) + "]")
    doc.xref_set_key(doc.pdf_catalog(), "AcroForm",
                     "<</Fields[" + " ".join(f"{p} 0 R" for p in parents) + "]>>")
    return _reopen(doc), kids


def _values(doc: pymupdf.Document) -> dict:
    return {f["xref"]: f["value"] for f in overlay.list_fields(doc)["fields"]}


def test_ticking_one_anonymous_box_leaves_the_other_untouched():
    doc, (first, second) = _anonymous_boxes()
    overlay.set_field(doc, 0, first, True)
    assert doc.xref_get_key(first, "AS") == ("name", "/Oui")
    assert doc.xref_get_key(second, "AS") == ("name", "/Off")
    assert doc.xref_get_key(second, "V") == ("null", "null")
    saved = _reopen(doc)
    assert _values(saved) == {first: True, second: False}
    assert saved.xref_get_key(second, "AS") == ("name", "/Off")


def test_unticking_one_anonymous_box_leaves_the_other_ticked():
    doc, (first, second) = _anonymous_boxes(("Oui", "Oui"))
    overlay.set_field(doc, 0, second, False)
    assert _values(_reopen(doc)) == {first: True, second: False}
    assert doc.xref_get_key(first, "V") == ("name", "/Oui")


def test_anonymous_radio_widgets_without_parent_are_each_their_own_field():
    doc, (first, second) = _anonymous_boxes(ff="/Ff 49152")
    overlay.set_field(doc, 0, first, True)
    assert _values(doc) == {first: True, second: False}
    overlay.set_field(doc, 0, second, True)
    assert _values(_reopen(doc)) == {first: True, second: True}


def test_reading_two_anonymous_boxes_one_ticked():
    doc, (first, second) = _anonymous_boxes(("Oui", "Off"))
    assert _values(doc) == {first: True, second: False}
    doc, (first, second) = _anonymous_boxes(("Off", "Oui"))
    assert _values(doc) == {first: False, second: True}


def test_kids_of_one_anonymous_parent_form_one_group_and_no_more():
    doc, ((a1, b1), (a2, b2)) = _anonymous_parents()
    overlay.set_field(doc, 0, a1, True)
    assert _values(doc) == {a1: True, b1: False, a2: False, b2: False}
    overlay.set_field(doc, 0, b2, True)
    assert _values(doc) == {a1: True, b1: False, a2: False, b2: True}
    overlay.set_field(doc, 0, b1, True)  # the choice moves inside the first field only
    saved = _reopen(doc)
    assert _values(saved) == {a1: False, b1: True, a2: False, b2: True}
    assert saved.xref_get_key(a1, "AS") == ("name", "/Off")
    assert saved.xref_get_key(a2, "AS") == ("name", "/Off")

"""Step 25, security pass: widgets whose /T is an empty string are joined into one field.

Defect: ``_members`` of ``app/engine/overlay.py`` (rule of B59 to B64 of step 25) joins a
widget that is its own field to its « flat » siblings when it carries a /T, comparing the
texts of the /T. A /T that is the empty string ``()`` is a /T: every top level widget of the
document with ``/T()`` (and the same kind, or any non button kind) becomes one field. The full
name of such a widget is empty, and the rule closed by step 08 (point 22, test
``test_e08_b22_cocher_une_case_sans_nom_t.py``) says a widget whose full field name is empty
never shares a group with another anonymous widget; 4b0af17 kept two ``/T()`` boxes apart
(``field_name or ""`` empty: own field only).

Two effects: ticking one ``/T()`` box ticks the other; redacting a zone over one ``/T()``
text field erases the value of another ``/T()`` text field of another page, out of the zone
(``_forget_value`` of ``app/engine/structure.py`` through ``overlay.field_xrefs``).

Expected: a widget whose full name is empty (no /T, or an empty /T) is its own field; a tick
or a redaction changes it alone (and the widgets of its own field dictionary).
"""

from __future__ import annotations

import pymupdf

from app.engine import document, overlay, structure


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


def _reopen(doc: pymupdf.Document) -> pymupdf.Document:
    return pymupdf.open("pdf", doc.tobytes())


def _empty_named_boxes() -> tuple[pymupdf.Document, list[int]]:
    """Two check boxes /T() of one page, each a field of /AcroForm/Fields, both Off."""
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    xrefs = []
    for i in range(2):
        ap = _appearance(doc, "Oui")
        x = doc.get_new_xref()
        doc.update_object(x, f"<</Type/Annot/Subtype/Widget/FT/Btn/T()/Rect[{50 + 60 * i} 700 "
                             f"{66 + 60 * i} 716]/P {page.xref} 0 R/F 4/AS/Off{ap}>>")
        xrefs.append(x)
    doc.xref_set_key(page.xref, "Annots", "[" + " ".join(f"{x} 0 R" for x in xrefs) + "]")
    doc.xref_set_key(doc.pdf_catalog(), "AcroForm",
                     "<</Fields[" + " ".join(f"{x} 0 R" for x in xrefs) + "]>>")
    return _reopen(doc), xrefs


def test_ticking_one_box_of_empty_name_leaves_the_other_off():
    doc, (first, second) = _empty_named_boxes()
    names = [w.field_name for w in doc[0].widgets()]
    if names not in (["", ""], [None, None]):
        raise PreconditionError(f"the full names are not empty: {names}")
    overlay.set_field(doc, 0, first, True)
    assert doc.xref_get_key(first, "AS") == ("name", "/Oui")
    assert doc.xref_get_key(second, "AS") == ("name", "/Off"), \
        "ticking one box of empty name ticked another field"


ZONE = pymupdf.Rect(90, 110, 310, 150)  # page 1, over the widget at [100 700 300 720] of the file
OTHER = "Valeur-page2-5521"


def _empty_named_texts() -> bytes:
    """Two text fields /T(), one widget each: page 1 under the zone, page 2 far from it."""
    doc = pymupdf.open()
    doc.new_page(width=595, height=842)
    doc.new_page(width=595, height=842)
    xrefs = []
    for n, value in enumerate(("Zone-1", OTHER)):
        x = doc.get_new_xref()
        doc.update_object(x, f"<</Type/Annot/Subtype/Widget/FT/Tx/T()/V({value})"
                             f"/Rect[100 {700 - 300 * n} 300 {720 - 300 * n}]/P {doc.page_xref(n)} 0 R"
                             "/F 4/DA(/Helv 12 Tf 0 g)>>")
        doc.xref_set_key(doc.page_xref(n), "Annots", f"[{x} 0 R]")
        xrefs.append(x)
    doc.xref_set_key(doc.pdf_catalog(), "AcroForm",
                     "<</Fields[" + " ".join(f"{x} 0 R" for x in xrefs) + "]/DA(/Helv 0 Tf 0 g)"
                     "/DR<</Font<</Helv<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>>>>>>>")
    doc = _reopen(doc)
    doc[0].add_redact_annot(ZONE)
    return doc.tobytes()


def test_redacting_a_field_of_empty_name_keeps_another_of_another_page(tmp_path):
    document.open_bytes(_empty_named_texts(), name="vides.pdf", discard=True)
    with document.locked() as doc:
        if [w.rect.intersects(ZONE) for w in doc[0].widgets()] != [True]:
            raise PreconditionError("the zone does not cover the widget of page 1")
        if [w.field_value for w in doc[1].widgets()] != [OTHER]:
            raise PreconditionError("page 2 does not show its own value")
    structure.apply_redactions(0, document.info()["revision"])
    target = tmp_path / "out.pdf"
    document.save(str(target))
    out = pymupdf.open(target)
    assert [w.field_value for w in out[1].widgets()] == [OTHER], \
        "the redaction of page 1 erased the value of another field of page 2"

"""Step 08, point 22: two check boxes of one field (« Oui », « Non ») stay ticked together.

Defect: a check box field whose two widgets carry different export values (Oui and
Non, the usual question of a printed administrative form) is filled through
POST /api/overlay/field. Ticking « Oui » then « Non » leaves both widgets ticked
(/AS /Oui and /AS /Non), both listed as checked by GET /api/overlay/fields, and the
saved file shows the two answers, while the field holds a single value (Non).

Expected: one field, one value. Ticking « Non » unticks « Oui » (its /AS becomes
/Off, it reads back unchecked), as a radio group does and as PDF readers treat a
check box field whose widgets have different export values. The value of the
field is the name /Non, read back once the file is opened again.
"""

from __future__ import annotations

import pymupdf

from app.engine import document, overlay


def _oui_non_pdf() -> bytes:
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    page.insert_text((50, 40), "Êtes-vous propriétaire ?", fontsize=12)
    for i, label in enumerate(("Oui", "Non")):
        page.insert_text((72 + 60 * i, 62), label, fontsize=10)
        w = pymupdf.Widget()
        w.field_type = pymupdf.PDF_WIDGET_TYPE_CHECKBOX
        w.field_name = f"tmp{i}"
        w.rect = pymupdf.Rect(50 + 60 * i, 50, 66 + 60 * i, 66)
        page.add_widget(w)
    kids = [w.xref for w in page.widgets()]
    for xref, state in zip(kids, ("Oui", "Non")):
        for key in ("AP/N", "AP/D"):
            kind, value = doc.xref_get_key(xref, key)
            if kind == "dict":
                doc.xref_set_key(xref, key, value.replace("/Yes", "/" + state))
        doc.xref_set_key(xref, "AS", "/Off")
        for key in ("V", "T", "FT", "Ff"):
            doc.xref_set_key(xref, key, "null")
    parent = doc.get_new_xref()
    doc.update_object(parent, f"<</FT/Btn/T(proprietaire)/V/Off/Kids[{kids[0]} 0 R {kids[1]} 0 R]>>")
    for xref in kids:
        doc.xref_set_key(xref, "Parent", f"{parent} 0 R")
    doc.xref_set_key(doc.pdf_catalog(), "AcroForm/Fields", f"[{parent} 0 R]")
    data = doc.tobytes()
    doc.close()
    return data


def _fields():
    with document.locked() as doc:
        return {f["on_state"]: f for f in overlay.list_fields(doc)["fields"]}


def _tick(field):
    with document.locked() as doc:
        args = overlay.check_field(doc, field["page"], field["xref"], True)
        document.apply("set_field", lambda d: overlay.set_field(d, **args), label="Remplissage d'un champ")


def test_ticking_non_unticks_oui_of_the_same_field(tmp_path):
    document.open_bytes(_oui_non_pdf(), name="oui_non.pdf")
    start = _fields()
    # precondition: one field, two check boxes of export values Oui and Non, none ticked
    assert sorted(start) == ["Non", "Oui"]
    assert {f["name"] for f in start.values()} == {"proprietaire"}
    assert {f["kind"] for f in start.values()} == {"checkbox"}
    assert not start["Oui"]["value"] and not start["Non"]["value"]

    _tick(start["Oui"])
    assert _fields()["Oui"]["value"] is True  # precondition: the first answer is written
    _tick(_fields()["Non"])

    after = _fields()
    assert after["Non"]["value"] is True
    assert after["Oui"]["value"] is False, "« Oui » still reads ticked once « Non » is ticked"

    target = tmp_path / "oui_non_rempli.pdf"
    document.save(str(target))
    doc = pymupdf.open(target)
    try:
        states = {overlay._decode_name(str(w.on_state())): doc.xref_get_key(w.xref, "AS")[1]
                  for w in doc[0].widgets()}
        parent = doc.xref_get_key(doc[0].first_widget.xref, "Parent")[1]
        value = doc.xref_get_key(int(parent.split()[0]), "V")
    finally:
        doc.close()
    assert states == {"Oui": "/Off", "Non": "/Non"}, f"saved file: {states}"
    # the field holds one value, the PDF name /Non, not the string (Non)
    assert value == ("name", "/Non"), f"saved file: /V = {value}"

    # opened again, the field reads the same single answer
    document.open_bytes(target.read_bytes(), name="oui_non_rempli.pdf")
    again = _fields()
    assert (again["Oui"]["value"], again["Non"]["value"]) == (False, True)

    # ticking « Oui » again unticks « Non »; unticking it leaves no answer
    _tick(again["Oui"])
    assert (_fields()["Oui"]["value"], _fields()["Non"]["value"]) == (True, False)
    with document.locked() as doc:
        args = overlay.check_field(doc, 0, _fields()["Oui"]["xref"], False)
        document.apply("set_field", lambda d: overlay.set_field(d, **args), label="Remplissage d'un champ")
    assert (_fields()["Oui"]["value"], _fields()["Non"]["value"]) == (False, False)

    # Ctrl+Z gives the former answer back
    document.undo()
    assert (_fields()["Oui"]["value"], _fields()["Non"]["value"]) == (True, False)

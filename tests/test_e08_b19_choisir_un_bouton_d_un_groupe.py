"""Step 08, point 22: choosing a button of a « flat » radio group leaves the former choice chosen too.

Defect: a radio group whose buttons are sibling widgets of one name (/T « nature »),
without a common parent field, exactly one of them in /AcroForm/Fields (the
« flat radio button group » that PyMuPDF's ``Page.repair_flat_rbgs`` documents).
« Résidence principale » is chosen. Choosing « Résidence secondaire » through
POST /api/overlay/field (the request the page sends on a click) answers 200, but
the API then reads both buttons chosen, and the saved file carries /AS and /V on
for both: ``_write_checkbox`` only walks the /Kids of the field dictionary, and a
flat group has none.

Expected (recette point 22, « bouton radio, un seul coché par groupe »): after the
choice, one button chosen, read back by the API and in the saved file (/AS of the
former button /Off); Ctrl+Z gives back the former choice.

Category closed: a group is every radio (or check box) widget of one full field
name, common parent or not; /V (on the parent, or on each sibling) and /AS follow
the choice, read back after saving and reopening. Reading (B20, regression of
775c95c): a group without /V whose button has an /AS other than Off reads that
button chosen, check box alike.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request

import pymupdf

from app.engine import document

RADIO = "/FT/Btn/Ff 49152/T(nature)"


def _flat_group_pdf() -> bytes:
    """Three radio widgets of the name « nature », no parent; the first one chosen."""
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    page.insert_text((50, 750), "Nature : principale, secondaire, SCI", fontsize=10)
    xrefs = []
    for i, (state, chosen) in enumerate([("RP", True), ("RS", False), ("SCI", False)]):
        on = doc.get_new_xref()
        doc.update_object(on, "<</Type/XObject/Subtype/Form/BBox[0 0 16 16]>>")
        doc.update_stream(on, b"0 0 0 rg 4 4 8 8 re f")
        off = doc.get_new_xref()
        doc.update_object(off, "<</Type/XObject/Subtype/Form/BBox[0 0 16 16]>>")
        doc.update_stream(off, b"")
        x = doc.get_new_xref()
        mark = f"/{state}" if chosen else "/Off"
        doc.update_object(x, f"<</Type/Annot/Subtype/Widget/Rect[{50 + 60 * i} 700 {66 + 60 * i} 716]"
                             f"/P {page.xref} 0 R/F 4{RADIO}/V{mark}/AS{mark}"
                             f"/AP<</N<</{state} {on} 0 R/Off {off} 0 R>>>>>>")
        xrefs.append(x)
    doc.xref_set_key(page.xref, "Annots", "[" + " ".join(f"{x} 0 R" for x in xrefs) + "]")
    doc.xref_set_key(doc.pdf_catalog(), "AcroForm", f"<</Fields[{xrefs[0]} 0 R]>>")
    data = doc.tobytes()
    doc.close()
    return data


def _call(server, path, body=None):
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(server.url + path, data=data, method="GET" if body is None else "POST",
                                 headers={**server.headers(), "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, json.load(r)
    except urllib.error.HTTPError as e:
        return e.code, json.load(e)


def _chosen(server) -> list[str]:
    return [f["on_state"] for f in _call(server, "/api/overlay/fields")[1]["fields"] if f["value"]]


def test_choosing_a_button_of_a_flat_group_unchooses_the_other(make_server, tmp_path):
    server = make_server()
    document.open_bytes(_flat_group_pdf(), name="nature.pdf")
    status, listed = _call(server, "/api/overlay/fields")
    assert status == 200
    # precondition: one group of three radios, « RP » chosen
    assert [(f["kind"], f["name"], f["on_state"]) for f in listed["fields"]] == [
        ("radio", "nature", "RP"), ("radio", "nature", "RS"), ("radio", "nature", "SCI")]
    assert _chosen(server) == ["RP"]

    rs = listed["fields"][1]
    status, info = _call(server, "/api/overlay/field", {"page": 0, "xref": rs["xref"], "value": True,
                                                        "doc_token": listed["doc_token"]})
    assert status == 200, info
    assert _chosen(server) == ["RS"], "two buttons of one radio group read chosen"

    target = tmp_path / "nature_rempli.pdf"
    document.save(str(target))
    doc = pymupdf.open(target)
    try:
        page = doc[0]
        states = [doc.xref_get_key(w.xref, "AS")[1] for w in page.widgets()]
    finally:
        doc.close()
    assert states == ["/Off", "/RS", "/Off"], f"saved file shows {states}"

    document.undo()
    assert _chosen(server) == ["RP"]


def _values_after_reopen(path) -> list[tuple]:
    doc = pymupdf.open(path)
    try:
        page = doc[0]
        return [(doc.xref_get_key(w.xref, "V")[1], doc.xref_get_key(w.xref, "AS")[1]) for w in page.widgets()]
    finally:
        doc.close()


def test_every_sibling_of_a_flat_group_carries_the_value_after_reopening(make_server, tmp_path):
    """Without a common parent, /V of each sibling follows the choice, and the reopened file reads it."""
    server = make_server()
    document.open_bytes(_flat_group_pdf(), name="nature.pdf")
    listed = _call(server, "/api/overlay/fields")[1]
    sci = listed["fields"][2]
    status, info = _call(server, "/api/overlay/field", {"page": 0, "xref": sci["xref"], "value": True,
                                                        "doc_token": listed["doc_token"]})
    assert status == 200, info
    target = tmp_path / "nature_sci.pdf"
    document.save(str(target))
    assert _values_after_reopen(target) == [("/SCI", "/Off"), ("/SCI", "/Off"), ("/SCI", "/SCI")]
    document.open_bytes(target.read_bytes(), name="nature_sci.pdf")
    assert _chosen(server) == ["SCI"]


def _parent_group_pdf(kind_flags: int, states: list[str], marks: list[str]) -> bytes:
    """One field « g » with a common parent and no /V; each widget's /AS as given."""
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    parent = doc.get_new_xref()
    kids = []
    for i, (state, mark) in enumerate(zip(states, marks)):
        on = doc.get_new_xref()
        doc.update_object(on, "<</Type/XObject/Subtype/Form/BBox[0 0 16 16]>>")
        doc.update_stream(on, b"0 0 0 rg 4 4 8 8 re f")
        x = doc.get_new_xref()
        doc.update_object(x, f"<</Type/Annot/Subtype/Widget/Rect[{50 + 60 * i} 700 {66 + 60 * i} 716]"
                             f"/P {page.xref} 0 R/F 4/Parent {parent} 0 R/AS/{mark}"
                             f"/AP<</N<</{state} {on} 0 R/Off {on} 0 R>>>>>>")
        kids.append(x)
    doc.update_object(parent, f"<</FT/Btn/Ff {kind_flags}/T(g)/Kids[{' '.join(f'{k} 0 R' for k in kids)}]>>")
    doc.xref_set_key(page.xref, "Annots", "[" + " ".join(f"{k} 0 R" for k in kids) + "]")
    doc.xref_set_key(doc.pdf_catalog(), "AcroForm", f"<</Fields[{parent} 0 R]>>")
    data = doc.tobytes()
    doc.close()
    return data


def test_a_group_without_value_is_read_from_the_appearance_state(make_server):
    """B20: no /V, one button /AS on: read chosen (radio and check box alike)."""
    server = make_server()
    document.open_bytes(_parent_group_pdf(49152, ["RP", "RS"], ["Off", "RS"]), name="radio.pdf")
    assert _chosen(server) == ["RS"]
    document.open_bytes(_parent_group_pdf(0, ["Oui"], ["Oui"]), name="case.pdf")
    assert _chosen(server) == ["Oui"]
    document.open_bytes(_parent_group_pdf(0, ["Oui"], ["Off"]), name="case_vide.pdf")
    assert _chosen(server) == []

"""Step 08, point 22: a check box whose export value is an accented Latin-1 name cannot be ticked.

Defect: a check box field whose export value is a PDF name written in Latin-1
(/Mari#E9, « Marié », as older French forms carry it) is ticked through
POST /api/overlay/field, the request the page sends on a click. The route answers
422 operation_failed with the English detail « TypeError: in method
'pdf_dict_put_name', argument 3 of type 'char const *' » and the box stays
unticked: ``_write_checkbox`` reads the on state by ``pdf_to_name`` and writes it
back by ``pdf_dict_put_name``, which refuses the text read. Same refusal for a
field of two widgets (/Peut#EAtre and /Non) once the accented one is ticked.

Expected (recette point 22): the box is written at its own export value: 200,
read back ticked by the API, /AS and /V the name /Mari#E9 in the saved file,
ticked again once the file is opened; Ctrl+Z unticks it.

The category: every state name read in the PDF is written back byte for byte
(Latin-1, UTF-8, #20, #23, #2F, a control character, a very long name), for a
check box of one widget and for a field of two widgets.

``xref_get_key`` hands a name as its raw bytes (``/Mari\\udce9``) and reads /V on
the widget only: the names are checked in ``xref_object``, which prints them as
written in the file (#XX), on the widget or on its parent field.
"""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.request

import pymupdf
import pytest

from app.engine import document

# raw state names as written in the file, and the text the panel shows
NAMES = [
    ("Mari#E9", "Marié"),            # Latin-1
    ("Mari#C3#A9", "Marié"),         # UTF-8
    ("Peut#20#EAtre", "Peut être"),  # a space and Latin-1
    ("Num#23", "Num#"),
    ("Oui#2FNon", "Oui/Non"),
    ("Bip#07", "Bip\x07"),           # a control character
    ("L" + "o" * 120 + "ng", "L" + "o" * 120 + "ng"),
]


def _box_pdf(states: list[str], name: str = "situation") -> bytes:
    """A check box field: one widget per state, each its own export value."""
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    page.insert_text((72, 40), "Marié", fontsize=10)
    for i in range(len(states)):
        w = pymupdf.Widget()
        w.field_type = pymupdf.PDF_WIDGET_TYPE_CHECKBOX
        w.field_name = f"{name}{i}"
        w.rect = pymupdf.Rect(50 + 60 * i, 50, 66 + 60 * i, 66)
        page.add_widget(w)
    kids = [w.xref for w in page.widgets()]
    for xref, state in zip(kids, states):
        for key in ("AP/N", "AP/D"):
            kind, value = doc.xref_get_key(xref, key)
            if kind == "dict":
                doc.xref_set_key(xref, key, value.replace("/Yes", "/" + state))
        doc.xref_set_key(xref, "AS", "/Off")
        doc.xref_set_key(xref, "V", "/Off")
    if len(kids) > 1:
        for xref in kids:
            for key in ("V", "T", "FT", "Ff"):
                doc.xref_set_key(xref, key, "null")
        parent = doc.get_new_xref()
        refs = " ".join(f"{k} 0 R" for k in kids)
        doc.update_object(parent, f"<</FT/Btn/T({name})/V/Off/Kids[{refs}]>>")
        for xref in kids:
            doc.xref_set_key(xref, "Parent", f"{parent} 0 R")
        doc.xref_set_key(doc.pdf_catalog(), "AcroForm/Fields", f"[{parent} 0 R]")
    data = doc.tobytes()
    doc.close()
    return data


def _marie_pdf() -> bytes:
    return _box_pdf(["Mari#E9"])


def _call(server, path, body=None):
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(server.url + path, data=data, method="GET" if body is None else "POST",
                                 headers={**server.headers(), "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, json.load(r)
    except urllib.error.HTTPError as e:
        return e.code, json.load(e)


_NAME_OF = r" (/[^\s/<>\[\]()]*)"


def _key(doc, xref, key):
    """The name of ``key`` as written in the file (#XX), read on the object or its parents."""
    for _ in range(8):
        found = re.search(r"/" + key + _NAME_OF, doc.xref_object(xref, compressed=False))
        if found:
            return found.group(1)
        kind, parent = doc.xref_get_key(xref, "Parent")
        if kind != "xref":
            return None
        xref = int(parent.split()[0])
    return None


def _tick(server, box, listed, value=True):
    return _call(server, "/api/overlay/field", {"page": 0, "xref": box["xref"], "value": value,
                                                 "doc_token": listed["doc_token"]})


def test_a_latin1_export_value_is_ticked(make_server, tmp_path):
    server = make_server()
    document.open_bytes(_marie_pdf(), name="situation.pdf")
    status, listed = _call(server, "/api/overlay/fields")
    assert status == 200
    (box,) = listed["fields"]
    # precondition: one check box, unticked, of export value « Marié »
    assert box["kind"] == "checkbox" and box["value"] is False
    assert box["on_state"] == "Marié"

    status, info = _tick(server, box, listed)
    assert status == 200, f"ticking « Marié » refused: {status} {info}"
    assert _call(server, "/api/overlay/fields")[1]["fields"][0]["value"] is True

    target = tmp_path / "situation_rempli.pdf"
    document.save(str(target))
    doc = pymupdf.open(target)
    try:
        xref = doc[0].first_widget.xref
        assert _key(doc, xref, "AS") == "/Mari#E9"
        assert _key(doc, xref, "V") == "/Mari#E9"
    finally:
        doc.close()
    document.open_bytes(target.read_bytes(), name="situation_rempli.pdf", discard=True)
    assert _call(server, "/api/overlay/fields")[1]["fields"][0]["value"] is True

    # Ctrl+Z after a tick: unticked again
    listed = _call(server, "/api/overlay/fields")[1]
    assert _tick(server, listed["fields"][0], listed, False)[0] == 200
    assert _call(server, "/api/overlay/fields")[1]["fields"][0]["value"] is False
    document.undo()
    assert _call(server, "/api/overlay/fields")[1]["fields"][0]["value"] is True


@pytest.mark.parametrize("raw,text", NAMES, ids=[n[0][:12] for n in NAMES])
def test_every_state_name_is_written_back_byte_for_byte(make_server, tmp_path, raw, text):
    server = make_server()
    document.open_bytes(_box_pdf([raw]), name="nom.pdf")
    listed = _call(server, "/api/overlay/fields")[1]
    (box,) = listed["fields"]
    assert box["on_state"] == text
    status, info = _tick(server, box, listed)
    assert status == 200, f"ticking {raw!r} refused: {status} {info}"
    assert _call(server, "/api/overlay/fields")[1]["fields"][0]["value"] is True
    target = tmp_path / "nom_rempli.pdf"
    document.save(str(target))
    doc = pymupdf.open(target)
    try:
        xref = doc[0].first_widget.xref
        assert _key(doc, xref, "AS") == "/" + raw
        assert _key(doc, xref, "V") == "/" + raw
    finally:
        doc.close()
    document.open_bytes(target.read_bytes(), name="nom_rempli.pdf", discard=True)
    listed = _call(server, "/api/overlay/fields")[1]
    assert listed["fields"][0]["value"] is True
    status, _ = _tick(server, listed["fields"][0], listed, False)
    assert status == 200
    assert _call(server, "/api/overlay/fields")[1]["fields"][0]["value"] is False


def test_a_field_of_two_widgets_peut_etre_and_non(make_server, tmp_path):
    server = make_server()
    document.open_bytes(_box_pdf(["Peut#EAtre", "Non"], "avis"), name="avis.pdf")
    listed = _call(server, "/api/overlay/fields")[1]
    peut, non = listed["fields"]
    assert (peut["on_state"], non["on_state"]) == ("Peutêtre", "Non")
    status, info = _tick(server, peut, listed)
    assert status == 200, f"ticking « Peutêtre » refused: {status} {info}"
    assert [f["value"] for f in _call(server, "/api/overlay/fields")[1]["fields"]] == [True, False]

    target = tmp_path / "avis_rempli.pdf"
    document.save(str(target))
    doc = pymupdf.open(target)
    try:
        a, b = [w.xref for w in doc[0].widgets()]
        assert (_key(doc, a, "AS"), _key(doc, b, "AS")) == ("/Peut#EAtre", "/Off")
        assert _key(doc, a, "V") == "/Peut#EAtre"
    finally:
        doc.close()

    # Ctrl+Z: the box is unticked again
    document.undo()
    assert [f["value"] for f in _call(server, "/api/overlay/fields")[1]["fields"]] == [False, False]

    # ticking « Non » unticks « Peutêtre »: one value for the field
    document.open_bytes(target.read_bytes(), name="avis_rempli.pdf", discard=True)
    listed = _call(server, "/api/overlay/fields")[1]
    assert [f["value"] for f in listed["fields"]] == [True, False]
    assert _tick(server, listed["fields"][1], listed)[0] == 200
    assert [f["value"] for f in _call(server, "/api/overlay/fields")[1]["fields"]] == [False, True]

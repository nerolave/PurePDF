"""Step 08, point 22: a field emptied on the page keeps its former value in the PDF.

Defect: the page sends the value "" when the user erases a text field (one line or
multiline) or the free text of an editable combo box, and leaves it
(POST /api/overlay/field). The route answers 200 and records a step « Remplissage
d'un champ » in the history, yet the field keeps the value it had: the fields read
back by the API, then the file saved and opened again, still carry the erased text.
(PyMuPDF writes no value at all for an empty text in ``Widget.update``.)

Expected: the value written is the one sent: after "", the field reads back empty,
through the API, in the saved file and in its appearance (no text
left in the rectangle), for every kind of field (a multiple choice list emptied of
its choices too); Ctrl+Z gives the former value back.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request

import pymupdf
import pytest

from app.engine import document, overlay
from fixtures import e08_formulaires_pdfs as f


def _post(server, body):
    req = urllib.request.Request(server.url + "/api/overlay/field", data=json.dumps(body).encode(),
                                 method="POST",
                                 headers={**server.headers(), "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, json.load(r)
    except urllib.error.HTTPError as e:
        return e.code, json.load(e)


def _fields(server):
    req = urllib.request.Request(server.url + "/api/overlay/fields", headers=server.headers())
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.load(r)


def _write(server, name, value):
    listed = _fields(server)
    field = next(x for x in listed["fields"] if x["name"] == name)
    return _post(server, {"page": 0, "xref": field["xref"], "value": value,
                          "doc_token": listed["doc_token"]})


def _values(server, name):
    return next(x for x in _fields(server)["fields"] if x["name"] == name)["values"]


def _value(server, name):
    return next(x for x in _fields(server)["fields"] if x["name"] == name)["value"]


@pytest.mark.parametrize("name, typed", [
    ("nom", "Jeanne Martin"),             # text of one line
    ("remarque", "Ligne une\nLigne deux"),  # multiline text
    ("ville_libre", "Nantes"),           # free text of an editable combo box
    ("couleurs", ["Vert", "Bleu"]),      # multiple choice list, every choice removed
])
def test_a_field_emptied_reads_back_empty(make_server, tmp_path, name, typed):
    server = make_server()
    document.open_bytes(f.kinds_pdf(), name="formulaire.pdf")
    # precondition: the value typed first is written and read back
    status, _ = _write(server, name, typed)
    assert status == 200
    assert (_values(server, name) if isinstance(typed, list) else _value(server, name)) == typed

    empty = [] if isinstance(typed, list) else ""
    status, info = _write(server, name, empty)
    assert status == 200 and info["undo_label"] == "Remplissage d'un champ"
    assert _value(server, name) == "", f"the field {name!r} still reads {_value(server, name)!r} once emptied"
    if isinstance(typed, list):
        assert _values(server, name) == []

    target = tmp_path / "vide.pdf"
    document.save(str(target))
    doc = pymupdf.open(target)
    try:
        (widget,) = [w for w in doc[0].widgets() if w.field_name == name]
        assert widget.field_value in ("", None), f"saved file: {name!r} = {widget.field_value!r}"
        if not isinstance(typed, list):
            # the appearance shows no text in the rectangle (a list shows its options)
            shown = doc[0].get_text("text", clip=widget.rect).strip()
            assert shown == "", f"saved file: {name!r} still shows {shown!r}"
        else:
            (reopened,) = [x for x in overlay.list_fields(doc)["fields"]
                           if x["name"] == name]
            assert reopened["values"] == []
    finally:
        doc.close()

    # Ctrl+Z gives the former value back
    document.undo()
    if isinstance(typed, list):
        assert _values(server, name) == typed
    else:
        assert _value(server, name) == typed

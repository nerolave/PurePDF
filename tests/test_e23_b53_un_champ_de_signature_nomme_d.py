"""Step 23, security pass of closing: a signature field named with half a UTF-16 character makes
``GET /api/overlay/fields`` answer 500.

Defect: the family of B30 (06/B10), fixed for ``GET /api/structure`` only. A PDF whose signature
field has the name ``/T <FEFFD800>`` (a UTF-16 string holding a lone high surrogate) is opened;
``overlay.other_widgets`` (``app/engine/overlay.py``, changed by step 23 for 08/B07) puts the name
PyMuPDF reads (``'\\udced\\udca0\\udc80'``) in the reply of ``GET /api/overlay/fields``, which no
JSON reply can encode: the server answers 500 Internal Server Error in plain text, and the page
gets no field of the document (the form layer is not drawn). Already so on 4cc04cc (control run).

Expected: as for ``GET /api/structure`` after B30, the reply is 200, every string readable
(an unpaired surrogate shown as U+FFFD), and the other fields of the page are listed.
"""

from __future__ import annotations

import json

import httpx
import pymupdf
import pytest

from app.engine import document


class Precondition(Exception):
    """The forged PDF is not what the test needs: no defect is claimed."""


def _forged() -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    text = pymupdf.Widget()
    text.field_type = pymupdf.PDF_WIDGET_TYPE_TEXT
    text.field_name = "nom"
    text.field_value = "abc"
    text.rect = pymupdf.Rect(50, 50, 250, 70)
    page.add_widget(text)
    sig = pymupdf.Widget()
    sig.field_type = pymupdf.PDF_WIDGET_TYPE_SIGNATURE
    sig.field_name = "signature"
    sig.rect = pymupdf.Rect(50, 100, 250, 140)
    page.add_widget(sig)
    doc = pymupdf.open(stream=doc.tobytes())
    for xref in range(1, doc.xref_length()):
        if doc.xref_get_key(xref, "T") == ("string", "signature"):
            doc.xref_set_key(xref, "T", "<FEFFD800>")
    return doc.tobytes()


def test_fields_answer_200_when_a_signature_field_name_holds_half_a_character(make_server, tmp_path):
    path = tmp_path / "demi.pdf"
    path.write_bytes(_forged())
    # precondition, read apart: the name of the signature field is half a character
    with pymupdf.open(path) as doc:
        names = [w.field_name for w in doc[0].widgets()]
    if "nom" not in names or not any(n and any(0xD800 <= ord(c) <= 0xDFFF for c in n) for n in names):
        raise Precondition(f"forged names are {names!r}")
    server = make_server()
    document.open_path(str(path), discard=True)

    r = httpx.get(f"{server.url}/api/overlay/fields", headers=server.headers(), timeout=60)

    assert r.status_code == 200, f"GET /api/overlay/fields: {r.status_code} {r.text[:120]}"
    body = r.json()
    assert [f["name"] for f in body["fields"]] == ["nom"]
    assert [o["kind"] for o in body["others"]] == ["signature"]


def _half_character_in(kind: int, key: str) -> bytes:
    """A PDF of one field ``cible`` of ``kind`` whose ``key`` holds half a UTF-16 character."""
    doc = pymupdf.open()
    page = doc.new_page()
    w = pymupdf.Widget()
    w.field_type = kind
    w.field_name = "cible"
    w.rect = pymupdf.Rect(50, 50, 250, 70)
    if kind == pymupdf.PDF_WIDGET_TYPE_COMBOBOX:
        w.choice_values = ["a", "b"]
        w.field_value = "a"
    elif kind == pymupdf.PDF_WIDGET_TYPE_TEXT:
        w.field_value = "abc"
    page.add_widget(w)
    doc = pymupdf.open(stream=doc.tobytes())
    for xref in range(1, doc.xref_length()):
        if doc.xref_get_key(xref, "T") == ("string", "cible"):
            doc.xref_set_key(xref, key, "[<FEFFD800> (b)]" if key == "Opt" else "<FEFFD800>")
    return doc.tobytes()


@pytest.mark.parametrize("kind, key", [
    (pymupdf.PDF_WIDGET_TYPE_TEXT, "T"), (pymupdf.PDF_WIDGET_TYPE_TEXT, "V"),
    (pymupdf.PDF_WIDGET_TYPE_COMBOBOX, "Opt"), (pymupdf.PDF_WIDGET_TYPE_COMBOBOX, "V"),
    (pymupdf.PDF_WIDGET_TYPE_BUTTON, "T"),
])
def test_fields_answer_200_for_half_a_character_in_any_field_string(make_server, tmp_path, kind, key):
    """The whole family: the name, value or option of any field, not only a signature name."""
    path = tmp_path / "demi.pdf"
    path.write_bytes(_half_character_in(kind, key))
    # precondition, read apart: the half character is written in the file
    if b"feffd800" not in path.read_bytes().lower():
        raise Precondition(f"the /{key} of the field does not hold <FEFFD800>")
    server = make_server()
    document.open_path(str(path), discard=True)

    r = httpx.get(f"{server.url}/api/overlay/fields", headers=server.headers(), timeout=60)

    assert r.status_code == 200, f"/{key} of a field of type {kind}: {r.status_code} {r.text[:120]}"
    body = r.json()
    assert len(body["fields"]) + len(body["others"]) == 1
    assert "\ufffd" in json.dumps(body, ensure_ascii=False)

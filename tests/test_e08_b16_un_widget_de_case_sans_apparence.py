"""Step 08, points 21 and 22: one check box widget without appearance makes the form unreadable (500).

Defect: a PDF whose check box field « choix » has two widgets, one of them
without /AP (a form that relies on NeedAppearances, as some generators write
it), next to an ordinary text field « nom ». GET /api/overlay/fields answers 500
Internal Server Error: ``_describe`` calls ``Widget.on_state()``, which fails
(TypeError: 'NoneType' object is not iterable) on the widget without /AP/N. The
page and the panel Formulaire then show no field at all of the document, the
text field included, and nothing can be filled.

Expected: never a 500. The fields list answers 200 and lists « nom » (and the
check box widgets it can describe), so the rest of the form stays fillable.

The category: a malformed or incomplete widget (no /AP, no /N, /N a stream,
/N with Off only, /AS absent) never brings the list down. It is listed inert
(read only, export value « Yes »), ticking it is refused with a code the page
words in French, the other widgets stay listed and fillable.
"""

from __future__ import annotations

import json
import pathlib
import urllib.error
import urllib.request

import pymupdf
import pytest

from app.engine import document

OVERLAY_JS = pathlib.Path(__file__).resolve().parents[1] / "app" / "static" / "overlay.js"

# how the widget « Non » is broken: (key, value) written on it
BROKEN = {
    "no_ap": ("AP", "null"),
    "no_n": ("AP/N", "null"),
    "n_stream": ("AP/N", None),  # /N the /Off stream itself
    "off_only": ("AP/N", "<</Off {off}>>"),
    "no_as": ("AS", "null"),
}


def _pdf(broken: str = "no_ap") -> bytes:
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    for i, state in enumerate(("Oui", "Non")):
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
    key, value = BROKEN[broken]
    off = doc.xref_get_key(kids[1], "AP/N/Off")[1]
    value = off if value is None else value.replace("{off}", off)
    doc.xref_set_key(kids[1], key, value)  # the widget « Non » is broken
    parent = doc.get_new_xref()
    doc.update_object(parent, f"<</FT/Btn/T(choix)/V/Off/Kids[{kids[0]} 0 R {kids[1]} 0 R]>>")
    for xref in kids:
        doc.xref_set_key(xref, "Parent", f"{parent} 0 R")
    w = pymupdf.Widget()
    w.field_type = pymupdf.PDF_WIDGET_TYPE_TEXT
    w.field_name = "nom"
    w.rect = pymupdf.Rect(50, 100, 250, 120)
    page.add_widget(w)
    nom = [x.xref for x in page.widgets() if x.field_name == "nom"][0]
    doc.xref_set_key(doc.pdf_catalog(), "AcroForm/Fields", f"[{parent} 0 R {nom} 0 R]")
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
        body = e.read()
        try:
            return e.code, json.loads(body)
        except ValueError:
            return e.code, body[:200]


def test_a_widget_without_appearance_leaves_the_form_readable(make_server):
    server = make_server()
    document.open_bytes(_pdf(), name="sans_apparence.pdf")
    req = urllib.request.Request(server.url + "/api/overlay/fields", headers=server.headers())
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            status, listed = r.status, json.load(r)
    except urllib.error.HTTPError as e:
        status, listed = e.code, e.read()[:200]
    assert status == 200, f"GET /api/overlay/fields: {status} {listed!r}"
    names = {f["name"] for f in listed["fields"]}
    assert "nom" in names, f"the text field is not listed: {names}"


@pytest.mark.parametrize("broken", list(BROKEN))
def test_a_broken_widget_is_inert_and_the_rest_fillable(make_server, broken):
    server = make_server()
    document.open_bytes(_pdf(broken), name="casse.pdf")
    status, listed = _call(server, "/api/overlay/fields")
    assert status == 200, f"GET /api/overlay/fields: {status} {listed!r}"
    by_state = {f["on_state"]: f for f in listed["fields"] if f["kind"] == "checkbox"}
    oui = by_state["Oui"]
    (nom,) = [f for f in listed["fields"] if f["name"] == "nom"]

    if broken == "no_as":
        # /AS absent: an ordinary box, unticked, tickable
        non = by_state["Non"]
        assert non["value"] is False and not non["readonly"]
        assert _call(server, "/api/overlay/field", {"page": 0, "xref": non["xref"], "value": True,
                                                     "doc_token": listed["doc_token"]})[0] == 200
        listed = _call(server, "/api/overlay/fields")[1]
    else:
        non = by_state["Yes"]  # the fallback export value of an unknown state
        assert non["readonly"] is True and non["value"] is False
        status, info = _call(server, "/api/overlay/field", {"page": 0, "xref": non["xref"], "value": True,
                                                             "doc_token": listed["doc_token"]})
        assert status == 409 and info["error"] == "field_no_appearance", (status, info)
        # the page words this refusal in French
        assert "field_no_appearance: \"Ce PDF ne permet pas de cocher cette case" in OVERLAY_JS.read_text("utf-8")

    # the other widgets stay fillable
    status, info = _call(server, "/api/overlay/field", {"page": 0, "xref": oui["xref"], "value": True,
                                                         "doc_token": listed["doc_token"]})
    assert status == 200, (status, info)
    listed = _call(server, "/api/overlay/fields")[1]
    status, info = _call(server, "/api/overlay/field", {"page": 0, "xref": nom["xref"], "value": "Dupont",
                                                         "doc_token": listed["doc_token"]})
    assert status == 200, (status, info)
    after = {f["xref"]: f for f in _call(server, "/api/overlay/fields")[1]["fields"]}
    assert after[oui["xref"]]["value"] is True
    assert after[nom["xref"]]["value"] == "Dupont"
    assert after[non["xref"]]["value"] is False

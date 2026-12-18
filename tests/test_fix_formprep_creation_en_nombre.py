"""Creating or copying many fields walks the document a constant number of times (2026-11-29).

``create_many`` and ``duplicate`` read every widget of the document again for each
field made: ``numbered_name`` built ``_all_names`` (every page, every widget), the
redraw of the new widget built ``_widget_map`` (the same walk), ``_copy`` described
its original and its copy by building the Fields of the whole page twice, and the
reply ``_many`` of the route built them once more per field returned. Measured on a
form of 600 widgets over 30 pages: 12.9 s for a « Tout créer » of 50 fields, 25.2 s
for the duplication of 50 fields, under the document lock.

The names given, the Fields returned and their order stay what they were: the second
half of this file compares them with the values recorded before the change.
"""
from __future__ import annotations

import hashlib
import json

import pymupdf
import pytest

from app.engine import document, formprep
from test_e29_formprep import Api

PAGES = 4
PER_PAGE = 12
MANY = 50


def _form(extra: dict | None = None) -> bytes:
    """Text fields on every page; ``extra``: page number -> names of more text fields."""
    doc = pymupdf.open()
    for p in range(PAGES):
        page = doc.new_page(width=595, height=842)
        names = [f"p{p}t{k}" for k in range(PER_PAGE)] + list((extra or {}).get(p, []))
        for k, name in enumerate(names):
            widget = pymupdf.Widget()
            widget.field_type = pymupdf.PDF_WIDGET_TYPE_TEXT
            widget.field_name = name
            # two columns at the top of the page, above y = 240
            widget.rect = pymupdf.Rect(20 + 290 * (k % 2), 20 + 22 * (k // 2), 280 + 290 * (k % 2),
                                       38 + 22 * (k // 2))
            page.add_widget(widget)
    data = doc.tobytes()
    doc.close()
    return data


def _cell(i: int) -> list[float]:
    """The i-th cell of a grid of five columns below the fields of the fixture."""
    column, row = i % 5, i // 5
    return [20 + 115 * column, 250 + 50 * row, 120 + 115 * column, 280 + 50 * row]


@pytest.fixture
def api(make_server):
    return Api(make_server())


@pytest.fixture
def walks(monkeypatch):
    """Count the functions that read every widget of the document, or of a page."""
    counts = {"_all_names": 0, "_page_entries": 0, "_widget_map": 0}

    def counted(name):
        real = getattr(formprep, name)

        def wrapper(*args, **kwargs):
            counts[name] += 1
            return real(*args, **kwargs)
        return wrapper

    for name in counts:
        monkeypatch.setattr(formprep, name, counted(name))
    return counts


def _post(api, op: str, token: str, **body) -> dict:
    """One write without the GET /fields of ``Api.write``, which walks the form itself."""
    status, reply = api.call(f"/api/formprep/{op}", {**body, "doc_token": token})
    if status != 200:
        raise RuntimeError(f"{op}: {status} {reply}")
    return reply


def _reset(walks: dict) -> None:
    for name in walks:
        walks[name] = 0


# ---- the number of walks ------------------------------------------------------------------

def test_create_many_walks_the_document_once_whatever_the_number_of_fields(api, walks):
    document.open_bytes(_form(), name="form.pdf")
    token = api.fields()["doc_token"]
    items = [{"kind": "text", "rect": _cell(i), "name": "Nom"} for i in range(MANY)]
    _reset(walks)
    reply = _post(api, "create-many", token, page=1, items=items)
    assert len(reply["fields"]) == MANY
    # one reading of the names for the whole batch, one of the Fields of the page for the
    # reply, and no walk of the document to redraw a widget whose page is known
    assert walks == {"_all_names": 1, "_page_entries": 1, "_widget_map": 0}


def test_create_many_of_the_engine_reads_the_names_once(walks):
    document.open_bytes(_form(), name="form.pdf")
    items = [{"kind": kind, "rect": _cell(i)} for i, kind in
             enumerate(["text", "checkbox", "combobox", "listbox", "date", "signature"] * 5)]
    with document.locked() as doc:
        args = formprep.check_create_many(doc, 2, items)
        _reset(walks)
        xrefs = document.apply("formprep_create_many", lambda d: formprep.create_many(d, **args),
                               label=args["label"])
    assert len(xrefs) == 30
    assert walks == {"_all_names": 1, "_page_entries": 0, "_widget_map": 0}


def test_duplicate_walks_the_document_once_whatever_the_number_of_fields(api, walks):
    document.open_bytes(_form(), name="form.pdf")
    made = [api.ok("create", page=1, kind=kind, rect=_cell(i))["field"] for i, kind in
            enumerate(["text", "text", "checkbox", "radio", "combobox", "listbox", "date", "signature"])]
    # a field whose look differs from the one of a field just created: its copy is written
    # by set_props and drawn again
    api.ok("props", page=1, xref=made[0]["xref"], props={"fill_color": "#ffee00", "border_width": 2})
    token = api.fields()["doc_token"]
    _reset(walks)
    reply = _post(api, "duplicate", token, page=1, xrefs=[m["xref"] for m in made], delta=[0, 120])
    assert len(reply["fields"]) == len(made)
    # the Fields of the page: once to check the request, once for the reply
    assert walks == {"_all_names": 1, "_page_entries": 2, "_widget_map": 0}

    token = api.fields()["doc_token"]
    _reset(walks)
    reply = _post(api, "copies", token, page=1, xref=made[0]["xref"], count=8, direction="down", step=40)
    assert len(reply["fields"]) == 8
    assert walks == {"_all_names": 1, "_page_entries": 2, "_widget_map": 0}


def test_move_replies_with_one_reading_of_the_page(api, walks):
    document.open_bytes(_form(), name="form.pdf")
    listed = [x for x in api.fields()["fields"] if x["page"] == 0]
    token = api.fields()["doc_token"]
    _reset(walks)
    reply = _post(api, "move", token, page=0, xrefs=[x["xref"] for x in listed], delta=[0, 300])
    assert [x["name"] for x in reply["fields"]] == [x["name"] for x in listed]
    assert walks["_page_entries"] == 2  # the check, then the reply


# ---- the same names and the same replies as before the change ---------------------------------

def _digest(value) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=True).encode()).hexdigest()


def _scenario(api) -> dict:
    """A form with names already taken on several pages, then a create-many of 50
    fields of every kind (one more lies on a field and is left out), a duplication of
    fields of every kind and a row of copies. What the replies and the form hold."""
    document.open_bytes(_form({0: ["Case2"], 2: ["Nom", "Nom2", "Texte1", "Texte3", "a.b", "Date1"]}),
                        name="form.pdf")
    # page 1, by the routes: a group of two radio buttons and a text field with its own look
    first = api.ok("create", page=1, kind="radio", rect=[20, 760, 40, 780])["field"]
    api.ok("create", page=1, kind="radio", rect=[60, 760, 80, 780], group=first["xref"])
    styled = api.ok("create", page=1, kind="text", rect=[100, 760, 220, 780], name="Style")["field"]
    api.ok("props", page=1, xref=styled["xref"],
           props={"fill_color": "#ffee00", "border_width": 2, "tooltip": "Aide", "multiline": True,
                  "font": "Times", "size": 9, "default": "abc"})
    kinds = ["text", "checkbox", "radio", "combobox", "listbox", "date", "signature"]
    bases = [None, "Nom", "a", "Texte", None, "Date", "Montant HT", "a.b"]
    items = []
    for i in range(MANY):
        item = {"kind": kinds[i % len(kinds)], "rect": _cell(i)}
        if bases[i % len(bases)] is not None:
            item["name"] = bases[i % len(bases)]
        if item["kind"] == "text" and i % 3 == 0:
            item["multiline"] = True
        items.append(item)
    items.insert(7, {"kind": "text", "rect": [30, 25, 100, 35], "name": "Couvert"})  # on p1t0
    created = api.ok("create-many", page=1, items=items)
    by_kind = {}
    for field in created["fields"]:
        by_kind.setdefault(field["kind"], field)
    # "date" is a text field with a date format: by_kind["text"] is a plain one, the date is the 6th
    sources = [styled["xref"], first["xref"], created["fields"][5]["xref"]] + \
        [by_kind[k]["xref"] for k in ("text", "checkbox", "radio", "combobox", "listbox", "signature")]
    duplicated = api.ok("duplicate", page=1, xrefs=sources, delta=[7, 9])
    copies = api.ok("copies", page=1, xref=styled["xref"], count=3, direction="right", step=125)
    listed = api.fields()
    return {
        "labels": [created["undo_label"], duplicated["undo_label"], copies["undo_label"]],
        "created": [x["name"] for x in created["fields"]],
        "duplicated": [x["name"] for x in duplicated["fields"]],
        "copies": [x["name"] for x in copies["fields"]],
        "replies": _digest([created["fields"], duplicated["fields"], copies["fields"]]),
        "form": _digest(listed["fields"]),
    }


# Recorded on the code before the change (commit aea849b), by this very scenario.
EXPECTED: dict = {
    "labels": ["Créer 50 champs", "Dupliquer 9 champs", "Créer 3 copies du champ Style"],
    "created": [
        "Texte2", "Nom3", "a2", "Texte", "Liste1", "Date", "Montant HT", "ab", "Case1", "Nom4",
        "a3", "Texte4", "Date2", "Date3", "Montant HT2", "ab2", "Radio2", "Nom5", "a4", "Texte5",
        "Signature1", "Date4", "Montant HT3", "ab3", "Deroulante1", "Nom6", "a5", "Texte6", "Texte7", "Date5",
        "Montant HT4", "ab4", "Liste2", "Nom7", "a6", "Texte8", "Case3", "Date6", "Montant HT5", "ab5",
        "Date7", "Nom8", "a7", "Texte9", "Radio3", "Date8", "Montant HT6", "ab6", "Signature2", "Nom9"],
    "duplicated": ["Texte10", "Radio1", "Date9", "Texte11", "Case4", "a2", "Deroulante2", "Liste3",
                   "Signature3"],
    "copies": ["Texte12", "Texte13", "Texte14"],
    "replies": "6a2bb4f22dd299e658919303006f7650f2d9cdc69f3ec18a9e3c543a42732b56",
    "form": "b8f1f5e9d8970a6d2ebf1e54ea9a5537944b000fc28c24dd12cfaab6ba338038",
}


def test_names_and_replies_are_those_of_before_the_change(api):
    got = _scenario(api)
    assert got == EXPECTED, json.dumps(got, ensure_ascii=False)


def test_a_missing_widget_of_the_reply_is_null_as_before(api):
    """``describe`` gave None for a widget that is not on the page; the reply of a
    move of nothing keeps the fields asked in their order."""
    document.open_bytes(_form(), name="form.pdf")
    with document.locked() as doc:
        xrefs = [w.xref for w in doc[0].widgets()][:3]
        got = formprep.describe_many(doc, 0, [xrefs[2], 999999, xrefs[0]])
        alone = [formprep.describe(doc, 0, x) for x in (xrefs[2], 999999, xrefs[0])]
    assert got == alone
    assert [g and g["name"] for g in got] == ["p0t2", None, "p0t0"]

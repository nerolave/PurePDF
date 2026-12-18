"""Routes of steps 29 and 30 under /api/formprep/: prepare a form (the « Préparer » part of « Formulaire »).

Every write checks its input under the document lock (``formprep.check_*``), then
the token of the document the panel read (``overlay.check_token``), then runs as
one step of the history (``document.apply``) with a French label. A refusal writes
nothing and leaves the history as it is. A reply is ``document.info()`` plus
``field``, the Field of the widget written (null after a deletion), or ``fields``
for the writes of several widgets (step 30). ``GET /detect`` and ``GET /required`` read only.
"""

from __future__ import annotations

import re
from typing import Any

from fastapi import APIRouter, Body

from app.engine import document, formdetect, formprep, overlay
from app.engine.document import DocumentError
from app.routes.overlay import _body

router = APIRouter(prefix="/api/formprep")


def _reply(page: int | None = None, xref: int | None = None) -> dict:
    with document.locked() as doc:
        field = formprep.describe(doc, page, xref) if xref is not None else None
    return {**document.info(), "field": field}


def _many(page: int, xrefs: list[int]) -> dict:
    with document.locked() as doc:
        fields = formprep.describe_many(doc, page, xrefs)
    return {**document.info(), "fields": fields}


@router.get("/fields")
def fields() -> dict:
    with document.locked() as doc:
        return {**formprep.list_fields(doc), "doc_token": overlay.doc_token(doc)}


@router.get("/detect")
def detect(page: str | None = None) -> dict:
    """Every page in one reply; with ``page`` (step 50), that page only, as one item of ``pages``.
    ``page`` is read as written digits only (B04): any other value is ``invalid_input``, as a
    page of a wrong type in a body, never the 422 of FastAPI nor the error of a too long number."""
    if page is not None and not re.fullmatch(r"-?[0-9]{1,9}", page):
        raise DocumentError("invalid_input", "page must be an integer")
    with document.locked() as doc:
        if page is None:
            return formdetect.detect(doc)
        return formdetect.detect_one(doc, overlay._page_no(doc, int(page)))


@router.get("/required")
def required() -> dict:
    """Step 50: the keys ``page:xref`` of the widgets of a required field; reads only."""
    with document.locked() as doc:
        return {"doc_token": overlay.doc_token(doc), "keys": formprep.required_keys(doc)}


@router.post("/create")
def create(body: Any = Body(None)) -> dict:
    b = _body(body)
    with document.locked() as doc:
        args = formprep.check_create(doc, b.get("page"), b.get("kind"), b.get("rect"), b.get("group"),
                                     b.get("name"), b.get("multiline"))
        overlay.check_token(doc, b.get("doc_token"))
        name = formprep.numbered_name(doc, args["name"], args["kind"])
        if args["group"] is not None:
            joined = formprep._radio_widgets(doc, args["group"])
            name = joined[1].field_name or name
        xref = document.apply("formprep_create", lambda d: formprep.create(d, **args),
                              label=f"Créer le champ {name}")
        return _reply(args["page"], xref)


@router.post("/create-many")
def create_many(body: Any = Body(None)) -> dict:
    b = _body(body)
    with document.locked() as doc:
        args = formprep.check_create_many(doc, b.get("page"), b.get("items"))
        overlay.check_token(doc, b.get("doc_token"))
        xrefs = document.apply("formprep_create_many", lambda d: formprep.create_many(d, **args),
                               label=args["label"])
        return _many(args["page"], xrefs)


@router.post("/create-pages")
def create_pages(body: Any = Body(None)) -> dict:
    """Step 50: the proposals of several pages created in one step of the history. ``revision``
    is the revision of the document the detection started on: any operation since (another
    gesture, Annuler) refuses the whole write, as a token read before it does."""
    b = _body(body)
    with document.locked() as doc:
        args = formprep.check_create_pages(doc, b.get("pages"))
        overlay.check_token(doc, b.get("doc_token"))
        revision = b.get("revision")
        if isinstance(revision, bool) or not isinstance(revision, int):
            raise DocumentError("invalid_input", "revision must be an integer")
        if revision != document.info()["revision"]:
            raise DocumentError("stale_document", "the document changed since the detection", status=409)
        xrefs = document.apply("formprep_create_pages", lambda d: formprep.create_pages(d, **args),
                               label=args["label"])
        return {**document.info(), "created": len(xrefs),
                "pages": [p["page"] for p in args["pages"]], "skipped": args["skipped"]}


@router.post("/duplicate")
def duplicate(body: Any = Body(None)) -> dict:
    b = _body(body)
    with document.locked() as doc:
        args = formprep.check_duplicate(doc, b.get("page"), b.get("xrefs"), b.get("delta"))
        overlay.check_token(doc, b.get("doc_token"))
        xrefs = document.apply("formprep_duplicate", lambda d: formprep.duplicate(d, **args),
                               label=args["label"])
        return _many(args["page"], xrefs)


@router.post("/copies")
def copies(body: Any = Body(None)) -> dict:
    b = _body(body)
    with document.locked() as doc:
        args = formprep.check_copies(doc, b.get("page"), b.get("xref"), b.get("count"), b.get("direction"),
                                     b.get("step"))
        overlay.check_token(doc, b.get("doc_token"))
        xrefs = document.apply("formprep_copies", lambda d: formprep.duplicate(d, **args),
                               label=args["label"])
        return _many(args["page"], xrefs)


@router.post("/move")
def move(body: Any = Body(None)) -> dict:
    b = _body(body)
    with document.locked() as doc:
        args = formprep.check_move(doc, b.get("page"), b.get("xrefs"), b.get("delta"))
        overlay.check_token(doc, b.get("doc_token"))
        if args["items"]:
            document.apply("formprep_move", lambda d: formprep.move_many(d, **args), label=args["label"],
                           pages=document.own_pages(doc, [args["page"]]))
        return _many(args["page"], list(b["xrefs"]))


@router.post("/arrange")
def arrange(body: Any = Body(None)) -> dict:
    b = _body(body)
    with document.locked() as doc:
        args = formprep.check_arrange(doc, b.get("page"), b.get("xrefs"), b.get("how"))
        overlay.check_token(doc, b.get("doc_token"))
        if args["items"]:
            document.apply("formprep_arrange", lambda d: formprep.move_many(d, **args), label=args["label"],
                           pages=document.own_pages(doc, [args["page"]]))
        return _many(args["page"], list(b["xrefs"]))


@router.post("/tab-order")
def tab_order(body: Any = Body(None)) -> dict:
    b = _body(body)
    with document.locked() as doc:
        args = formprep.check_tab_order(doc, b.get("page"), b.get("order"), b.get("sort"))
        overlay.check_token(doc, b.get("doc_token"))
        if args["changed"]:
            document.apply("formprep_tab_order", lambda d: formprep.tab_order(d, **args),
                           label="Changer l'ordre de tabulation", pages=document.own_pages(doc, [args["page"]]))
        target = doc[args["page"]]
        entries = sorted(formprep._page_entries(doc, args["page"], target), key=lambda e: e["tab"])
        return {**document.info(), "fields": formprep._readable(entries)}


@router.post("/rect")
def rect(body: Any = Body(None)) -> dict:
    b = _body(body)
    with document.locked() as doc:
        args = formprep.check_rect(doc, b.get("page"), b.get("xref"), b.get("rect"))
        overlay.check_token(doc, b.get("doc_token"))
        document.apply("formprep_rect", lambda d: formprep.set_rect(d, **args),
                       label=formprep.sizes_label(args["name"], args["resized"]),
                       pages=document.own_pages(doc, [args["page"]]))
        return _reply(args["page"], args["xref"])


@router.post("/props")
def props(body: Any = Body(None)) -> dict:
    b = _body(body)
    with document.locked() as doc:
        args = formprep.check_props(doc, b.get("page"), b.get("xref"), b.get("props"))
        overlay.check_token(doc, b.get("doc_token"))
        if args["changes"]:
            document.apply("formprep_props", lambda d: formprep.set_props(d, **args), label=args["label"])
        return _reply(args["page"], args["xref"])


@router.post("/delete")
def delete(body: Any = Body(None)) -> dict:
    b = _body(body)
    with document.locked() as doc:
        if "xrefs" in b:
            args = formprep.check_delete_many(doc, b.get("page"), b.get("xrefs"))
            overlay.check_token(doc, b.get("doc_token"))
            document.apply("formprep_delete", lambda d: formprep.delete_many(d, **args), label=args["label"])
            return _reply()
        args = formprep.check_delete(doc, b.get("page"), b.get("xref"))
        overlay.check_token(doc, b.get("doc_token"))
        document.apply("formprep_delete", lambda d: formprep.delete(d, **args),
                       label=f"Supprimer le champ {args['name']}")
        return _reply()

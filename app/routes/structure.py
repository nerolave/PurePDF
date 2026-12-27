"""Routes of the structure panel (step 06): read, metadata, redactions, protection,
and since step 13 the write of the task « Protection » (``/write``).

Bodies are read as plain JSON objects by ``_body`` and checked by the engine, so
that every refusal, a body that is not JSON included, carries a ``structure_...``
code the page translates.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request

from app.engine import structure
from app.engine.document import DocumentError
from app.routes.document import json_of

router = APIRouter(prefix="/api/structure")


async def _body(request: Request) -> dict:
    try:
        body = json_of(await request.body() or b"null")
    except ValueError:
        body = None
    if not isinstance(body, dict):
        raise DocumentError("structure_bad_request", "the body must be a JSON object", status=422)
    return body


@router.get("")
def describe() -> dict:
    return structure.describe()


@router.get("/protection")
def protection() -> dict:
    return structure.protection()


@router.post("/metadata")
def metadata(body: dict = Depends(_body)) -> dict:
    """``{metadata: {title, author, subject, keywords, creator, producer}, revision}``."""
    return structure.set_metadata(body.get("metadata"), body.get("revision"))


@router.post("/redactions/apply")
def redactions_apply(body: dict = Depends(_body)) -> dict:
    """``{page: number or null for every page, revision}``."""
    return structure.apply_redactions(body.get("page"), body.get("revision"))


@router.post("/redactions/remove")
def redactions_remove(body: dict = Depends(_body)) -> dict:
    """``{page: number or null for every page, revision}``."""
    return structure.remove_redactions(body.get("page"), body.get("revision"))


@router.get("/leftovers")
def leftovers() -> dict:
    """``{revision, pending, metadata, bookmarks, attachments}``: what a redaction does not reach."""
    return structure.leftovers()


@router.post("/leftovers/remove")
def leftovers_remove(body: dict = Depends(_body)) -> dict:
    """``{revision}``: the metadata, the bookmarks and the attached files go."""
    return structure.remove_leftovers(body.get("revision"))


@router.get("/marks")
def marks() -> dict:
    """Step 51: the pending marks of every page, ``{revision, marks: [...]}``."""
    return structure.marks()


@router.post("/marks/add")
def marks_add(body: dict = Depends(_body)) -> dict:
    """Step 51: ``{marks: [{page, rects}], gesture: "draw" | "selection", revision}``."""
    return structure.add_marks(body.get("marks"), body.get("revision"), body.get("gesture", "draw"))


@router.post("/marks/change")
def marks_change(body: dict = Depends(_body)) -> dict:
    """Step 51: ``{page, xref, rect, gesture: "move" | "resize", revision}``."""
    return structure.change_mark(body.get("page"), body.get("xref"), body.get("rect"),
                                 body.get("revision"), body.get("gesture", "move"))


@router.post("/marks/delete")
def marks_delete(body: dict = Depends(_body)) -> dict:
    """Step 51: ``{page, xref, revision}``."""
    return structure.delete_mark(body.get("page"), body.get("xref"), body.get("revision"))


@router.post("/find")
def find(body: dict = Depends(_body)) -> dict:
    """Step 51, « Chercher et masquer »: ``{kinds: [...], text}`` in the body, never in the
    address, so that no value asked reaches a log of the server."""
    return structure.find(body.get("kinds"), body.get("text"))


@router.post("/protect")
def protect(body: dict = Depends(_body)) -> dict:
    """``{password, confirmation, path, overwrite, revision, current_owner_password}`` ->
    ``info`` of the file written; the last is needed when the document is protected."""
    return structure.protect(body.get("password"), body.get("confirmation"), body.get("path"),
                             body.get("overwrite", False), body.get("revision"),
                             body.get("current_owner_password"))


@router.post("/unprotect")
def unprotect(body: dict = Depends(_body)) -> dict:
    """``{path, overwrite, revision, current_owner_password}`` -> ``info`` of the file written;
    no protection goes without its owner password (step 20, B12)."""
    return structure.unprotect(body.get("path"), body.get("overwrite", False),
                               body.get("revision"), body.get("current_owner_password"))


@router.post("/write")
def write(body: dict = Depends(_body)) -> dict:
    """Step 13, task « Protection »: ``{opening, permissions, owner, current_owner_password,
    watermark, path, overwrite, revision}`` -> ``info`` of the file written (contract at the
    head of app/engine/structure.py)."""
    settings = {k: body.get(k) for k in ("opening", "permissions", "owner",
                                          "current_owner_password", "watermark")}
    return structure.write_settings(settings, body.get("path"), body.get("overwrite", False),
                                    body.get("revision"))

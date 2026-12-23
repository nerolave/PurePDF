"""Routes of the current document: open, describe, render, save, undo, redo."""

from __future__ import annotations

import asyncio
import json
import time
from typing import Any

from fastapi import APIRouter, Body, Depends, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import Response
from pydantic import BaseModel, Field, ValidationError
from starlette.datastructures import UploadFile

from app.engine import document, secours
from app.engine.document import DocumentError

router = APIRouter(prefix="/api/document")

# Shown by the page after "Erreur inattendue : " for a code it does not translate.
INVALID_REQUEST = "Cette action n'a pas abouti. Réessayez."
UNSAVED_WAIT = 1.0  # s, under CLOSE_SLOW_MS of core.js


def validated(model: type[BaseModel], values: Any, code: str = "bad_request") -> BaseModel:
    """``values`` checked by the pydantic ``model``; a refusal is a coded DocumentError (422)
    that never quotes what was sent, where the default 422 reply of FastAPI copies the body
    (a password included) in its ``input`` field."""
    if not unicode_ok(values):
        raise DocumentError(code, INVALID_REQUEST, status=422)
    try:
        return model.model_validate(values)
    except ValidationError:
        raise DocumentError(code, INVALID_REQUEST, status=422) from None


def unicode_ok(value: Any) -> bool:
    """Whether every string of the JSON value ``value`` is valid Unicode.

    JSON may carry a lone surrogate (the escape ``\\ud800``): such a string can be neither a file name
    to write nor a reply to send, so the route refuses it before any action (B12 of step 03,
    B35 of step 23).
    """
    try:
        json.dumps(value, ensure_ascii=False).encode("utf-8")
    except (UnicodeEncodeError, RecursionError, ValueError):
        return False
    return True


def json_of(raw: bytes | str) -> Any:
    """The JSON value of ``raw``, for a route that reads its body (or a part of a form) itself.

    Every failure to read it is a ValueError, the only one the routes catch: a JSON nested
    too deep raises RecursionError in ``json.loads``, which would answer 500 (step 20, B34).
    The bodies FastAPI reads go through the handler of ``app/server.py`` instead.
    """
    try:
        value = json.loads(raw)
    except RecursionError:
        raise ValueError("the JSON is nested too deep") from None
    if not unicode_ok(value):
        raise ValueError("the JSON holds a string that is not valid Unicode")
    return value


def body_of(model: type[BaseModel], code: str = "bad_request"):
    """Dependency: the JSON body checked by ``model`` through ``validated``. Every route of
    ``app/routes`` that types its body uses it instead of a pydantic parameter."""

    def dependency(body: Any = Body(None)) -> BaseModel:
        return validated(model, body, code)

    return dependency


class OpenPath(BaseModel):
    path: str
    password: str | None = None
    discard: bool = False


class OpenFile(BaseModel):
    password: str | None = None
    discard: bool = False


class SaveRequest(BaseModel):
    path: str | None = None
    overwrite: bool = False
    confirm_unprotect: bool = False
    confirm_invalidate_signature: bool = False
    # step 52, « Enregistrer une copie »: the field « copy » of the body (BaseModel has a copy())
    as_copy: bool = Field(False, alias="copy")


@router.get("")
def get_info() -> dict:
    return document.info()


@router.get("/unsaved")
async def get_unsaved() -> dict:
    """``{modified: true | false | null}`` for the closing, null when a computation other than a
    reading holds the document for ``UNSAVED_WAIT`` s. Never in the pool of threads: MuPDF keeps
    Python for the whole of a page, and each change of thread would wait for the end of one."""
    deadline = time.monotonic() + UNSAVED_WAIT
    while (modified := document.unsaved()) is None and time.monotonic() < deadline:
        await asyncio.sleep(0.02)
    return {"modified": modified}


@router.post("/open-file")
async def open_file(request: Request) -> dict:
    """Multipart form ``file``, ``password`` and ``discard``, read by hand (see ``validated``)."""
    try:
        form = await request.form()
    except Exception:
        raise DocumentError("bad_request", INVALID_REQUEST, status=422) from None
    file = form.get("file")
    if not isinstance(file, UploadFile):
        raise DocumentError("bad_request", INVALID_REQUEST, status=422)
    # an empty field counts as absent, as FastAPI's Form() did
    options = validated(OpenFile, {k: form.get(k) for k in ("password", "discard") if form.get(k)})
    data = await file.read()
    return await run_in_threadpool(document.open_bytes, data, name=file.filename,
                                   password=options.password, discard=options.discard)


@router.post("/open-path")
def open_path(body: OpenPath = Depends(body_of(OpenPath))) -> dict:
    info = document.open_path(body.path, password=body.password, discard=body.discard)
    secours.sweep_soon(body.path)  # step 52: the old temporaries of its folder
    return info


@router.get("/page/{page_no}.png")
def page_png(page_no: int, zoom: float = 1.0, rev: int | None = None,
             page_rev: int | None = None) -> Response:
    """``rev``: the revision of the document; ``page_rev`` (step 42): that of the page."""
    return Response(document.render_png(page_no, zoom, revision=rev, page_revision=page_rev),
                    media_type="image/png", headers={"Cache-Control": "no-store"})


@router.post("/save")
def save(body: SaveRequest = Depends(body_of(SaveRequest))) -> dict:
    """Save to the document's own file (no path) or to ``path`` (save as)."""
    info = document.save(body.path, overwrite=body.overwrite,
                         confirm_unprotect=body.confirm_unprotect,
                         confirm_invalidate_signature=body.confirm_invalidate_signature,
                         copy=body.as_copy)
    if not body.as_copy:
        secours.forget()  # step 52: saved, its copy of rescue goes
    secours.sweep_soon(body.path or info.get("path"))
    return info


@router.post("/undo")
def undo() -> dict:
    return document.undo()


@router.post("/redo")
def redo() -> dict:
    return document.redo()

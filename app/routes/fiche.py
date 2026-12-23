"""Routes of step 90 under /api/fiche: the revision sheet made of the highlighted passages.

* ``GET  /api/fiche?rev=``   the passages (``app.engine.fiche.read``); ``complete`` false: ask again
* ``POST /api/fiche/copy``   ``{by, order, revision}`` -> ``{text, html}``
* ``POST /api/fiche/export`` ``{path, format, by, order, revision, overwrite?, confirm_unprotect?}``

``by`` is "title" or "color", ``order`` the ids of the passages kept, in their order. The caller
never sends a text: the sheet is made of what the engine reads in the document.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Body
from fastapi.responses import JSONResponse

from app.engine import fiche
from app.engine.document import DocumentError
from app.routes import annoter

router = APIRouter()
NO_STORE = {"Cache-Control": "no-store"}


def _names() -> dict:
    return annoter.settings()["names"]


def _dict(body: Any) -> dict:
    if not isinstance(body, dict):
        raise DocumentError("invalid_input", "the body must be a JSON object")
    return body


@router.get("/api/fiche")
def sheet(rev: int | None = None) -> JSONResponse:
    return JSONResponse(fiche.read(rev, _names()), headers=NO_STORE)


@router.post("/api/fiche/copy")
def copy(body: Any = Body(None)) -> JSONResponse:
    body = _dict(body)
    made = fiche.compose(body.get("by"), body.get("order"), _names(), body.get("revision"))
    return JSONResponse({"text": fiche.to_text(made), "html": fiche.to_html(made)}, headers=NO_STORE)


@router.post("/api/fiche/export")
def export(body: Any = Body(None)) -> dict:
    body = _dict(body)
    return fiche.export(body.get("path"), body.get("format"), body.get("by"), body.get("order"), _names(),
                        body.get("revision"), overwrite=body.get("overwrite") is True,
                        confirm_unprotect=body.get("confirm_unprotect") is True)

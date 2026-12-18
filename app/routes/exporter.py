"""Routes of step 62: export the document as text, Markdown or HTML.

Bodies are read as plain JSON objects and checked by the engine (``app/engine/exporter.py``).
The export runs in a thread: ``start`` answers at once, ``progress`` says how far it is,
``cancel`` stops it before anything is written.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Body

from app.engine import exporter
from app.engine.document import DocumentError
from app.routes.document import INVALID_REQUEST

router = APIRouter(prefix="/api/exporter")


def _object(body: Any) -> dict:
    if not isinstance(body, dict):
        raise DocumentError("bad_request", INVALID_REQUEST, status=422)
    return body


@router.post("/start")
def start(body: Any = Body(None)) -> dict:
    """``{path, format: "txt" | "md" | "html", pages?, overwrite?, confirm_unprotect?}``."""
    body = _object(body)
    return exporter.start(body.get("path"), body.get("format"), pages=body.get("pages"),
                          overwrite=body.get("overwrite") is True,
                          confirm_unprotect=body.get("confirm_unprotect") is True)


@router.get("/progress")
def progress() -> dict:
    """``{state, total, done, page, path, result?, error?}`` of the export running or last ended."""
    return exporter.progress()


@router.post("/cancel")
def cancel(body: Any = Body(None)) -> dict:
    """``{}`` -> the export asked to stop; no file is written."""
    _object(body)
    return exporter.cancel()

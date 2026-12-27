"""Routes of step 35: the scanned pages of the document, and « Rendre le texte modifiable ».

Bodies are read as plain JSON objects and checked by the engine, so that every refusal
carries a ``scanedit_...`` code (or ``ocr_unavailable``) the page translates.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Body

from app.engine import scanedit
from app.engine.document import DocumentError

router = APIRouter(prefix="/api/scanedit")


def _object(body: Any) -> dict:
    if not isinstance(body, dict):
        raise DocumentError("scanedit_bad_request", "the body must be a JSON object", status=422)
    return body


@router.get("/pages")
def pages() -> dict:
    """``{revision, pages}``: the scanned pages of the open document."""
    return scanedit.scanned()


@router.get("/analysis")
def analysis(page: int | None = None) -> dict:
    """``{revision, total, done, pages}``: the scanned pages found so far, ``page`` read first;
    the others are read in the background."""
    return scanedit.analysis(page)


@router.post("/start")
def start(body: Any = Body(None)) -> dict:
    """``{page, scope: "page" | "all", reader: null | "rapide" | "poussee"}`` -> the conversion started
    (see ``progress``), its pages read by the OCR or by an optional reader of ``/api/ia``."""
    body = _object(body)
    return scanedit.start(body.get("page"), body.get("scope"), body.get("reader"))


@router.get("/progress")
def progress() -> dict:
    """``{state, total, done, page, ...}`` of the conversion running or last ended."""
    return scanedit.progress()


@router.post("/cancel")
def cancel(body: Any = Body(None)) -> dict:
    """``{}`` -> the conversion asked to stop; nothing of it reaches the document."""
    _object(body)
    return scanedit.cancel()

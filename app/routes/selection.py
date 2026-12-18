"""Routes of step 33 under /api/selection/: what the tool « Sélectionner » reads and copies.

Every route only reads the document (``app.engine.selection``); the two writes put a file
apart, chosen by the human in the native dialog (convention 4: temporary file, then
replacement). An invalid input gets a coded DocumentError, never a 500.
"""

from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, Body
from fastapi.responses import Response

from app.engine import selection, tableaux
from app.engine.document import DocumentError

router = APIRouter(prefix="/api/selection")

NO_STORE = {"Cache-Control": "no-store"}


def _body(body: Any) -> dict:
    if not isinstance(body, dict):
        raise DocumentError("invalid_input", "the body must be a JSON object")
    try:
        json.dumps(body, ensure_ascii=False).encode("utf-8")
    except UnicodeEncodeError:
        raise DocumentError("invalid_input", "the body holds a string that is not valid Unicode") from None
    return body


@router.get("/page/{page_no}")
def page_layer(page_no: int, rev: int | None = None) -> dict:
    return selection.layer(page_no, rev)


@router.get("/tables/{page_no}")
def page_tables(page_no: int, rev: int | None = None) -> dict:
    return selection.tables(page_no, rev)


@router.get("/text")
def document_text(rev: int | None = None) -> dict:
    return selection.document_text(rev)


@router.get("/scans")
def scans(rev: int | None = None) -> dict:
    """The scanned pages still to read by the OCR, for the selection (recette 6 bis)."""
    return selection.scans(rev)


@router.get("/read/{page_no}")
def read_scan(page_no: int, rev: int | None = None) -> dict:
    """Read a scanned page by the OCR, kept in memory for the selection only; its layer. A
    plain function: FastAPI runs it in its pool of threads, the other calls go on meanwhile."""
    return selection.read_scan(page_no, rev)


@router.get("/image/{page_no}/{index}.png")
def image_png(page_no: int, index: int, rev: int | None = None) -> Response:
    data, _ = selection.image(page_no, index, rev)
    return Response(data, media_type="image/png", headers=NO_STORE)


@router.get("/image/{page_no}/{index}/file")
def image_file(page_no: int, index: int, rev: int | None = None) -> Response:
    data, ext = selection.image(page_no, index, rev, original=True)
    return Response(data, media_type="image/jpeg" if ext == ".jpg" else "image/png", headers=NO_STORE)


@router.get("/table/{page_no}/{index}.csv")
def table_csv(page_no: int, index: int, rev: int | None = None) -> Response:
    return Response(selection.table_csv(page_no, index, rev), media_type="text/csv; charset=utf-8",
                    headers=NO_STORE)


@router.post("/save-image")
def save_image(body: Any = Body(None)) -> dict:
    b = _body(body)
    return selection.save_image(b.get("page"), b.get("index"), b.get("path"), b.get("revision"))


@router.post("/save-table")
def save_table(body: Any = Body(None)) -> dict:
    """The table of the page in CSV, or with ``whole`` the whole table (step 74) in ``format``."""
    b = _body(body)
    if b.get("whole"):
        return tableaux.save(b.get("page"), b.get("index"), b.get("format"), b.get("path"), b.get("revision"))
    return selection.save_table(b.get("page"), b.get("index"), b.get("path"), b.get("revision"))

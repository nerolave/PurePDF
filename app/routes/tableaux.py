"""Routes of step 74 under /api/tableaux/: the whole tables of « Sélectionner ».

Every route only reads the document (``app.engine.tableaux``); the file chosen in the native
dialog is written by ``/api/selection/save-table``. Plain functions: FastAPI runs them in its
threads, the other calls go on during a long search.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Body
from fastapi.responses import Response

from app.engine import tableaux
from app.routes.selection import NO_STORE

router = APIRouter(prefix="/api/tableaux")

KINDS = {"csv": "text/csv; charset=utf-8",
         "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"}


@router.get("/pictures/{page_no}")
def pictures(page_no: int, rev: int | None = None) -> dict:
    """The tables of the page, those of its pictures read by the OCR included."""
    return tableaux.read_pictures(page_no, rev)


@router.get("/link/{page_no}")
def link(page_no: int, rev: int | None = None) -> dict:
    """Does the last table of the page go on at the top of the next one?"""
    return tableaux.link(page_no, rev)


@router.get("/whole/{page_no}/{index}")
def whole(page_no: int, index: int, rev: int | None = None) -> dict:
    return tableaux.whole_asked(page_no, index, rev)


@router.get("/progress")
def progress() -> dict:
    """The page being read for the whole table asked (step 91)."""
    return tableaux.progress()


@router.post("/stop")
def stop(_body: Any = Body(None)) -> dict:
    """Ends the reading of the whole table asked, at once (step 91). A body that cannot be read is refused."""
    return tableaux.stop()


@router.get("/file/{page_no}/{index}.{kind}")
def table_file(page_no: int, index: int, kind: str, rev: int | None = None) -> Response:
    data = tableaux.file_bytes(page_no, index, kind, rev)
    return Response(data, media_type=KINDS[kind], headers=NO_STORE)

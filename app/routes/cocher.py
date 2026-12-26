"""Routes of the tool "Cocher" (step 08) under /api/cocher/: find a drawn box, write marks.

Bodies are plain JSON checked by the engine: an invalid input gets a coded
DocumentError, never a 500. The write goes through ``document.apply`` with a
French label, after the check under the same lock.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Body

from app.engine import cocher, document
from app.engine.overlay import _page_no
from app.routes.overlay import _body

router = APIRouter(prefix="/api/cocher")


@router.post("/find")
def find(body: Any = Body(None)) -> dict:
    b = _body(body)
    with document.locked() as doc:
        return cocher.find(doc, b.get("page"), b.get("x"), b.get("y"), b.get("mark"))


@router.post("/write")
def write(body: Any = Body(None)) -> dict:
    b = _body(body)
    with document.locked() as doc:
        args = cocher.check_marks(doc, b.get("page"), b.get("marks"))
        count = len(args["marks"])
        label = "Cochage d'une case" if count == 1 else f"Cochage de {count} cases"
        document.apply("tick_boxes", lambda d: cocher.write_marks(d, **args), label=label,
                       pages=document.own_pages(doc, [args["page"]]))
    return document.info()


@router.get("/drawings/{page}")
def drawings(page: int) -> dict:
    """The small drawings of a page (boxes and marks), read back by the tests and the page."""
    with document.locked() as doc:
        page_no = _page_no(doc, page)
        return {"page": page_no, "shapes": cocher.shapes(doc, page_no),
                "drawings": cocher.marks_on(doc, page_no),
                "written": cocher.written_marks(doc, page_no)}

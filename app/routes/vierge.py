"""Route of step 22: POST /api/blank opens the blank document in place of the current one."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.engine import convert, vierge
from app.routes.document import body_of

router = APIRouter(prefix="/api")


class Blank(BaseModel):
    discard: bool = False
    revision: int | None = None


@router.post("/blank")
def blank(body: Blank = Depends(body_of(Blank))) -> dict:
    # The state a discard is given on, as for « Images vers PDF »: the revision the page sends
    # (the document it showed when the human agreed), else the one the last refusal asked about.
    revision = body.revision if body.revision is not None else convert.asked_revision()
    return vierge.new_blank(body.discard, revision)


@router.post("/document/close")
def close(body: Blank = Depends(body_of(Blank))) -> dict:
    # « Fermer le document »: the same agreement as the blank page before dropping changes
    revision = body.revision if body.revision is not None else convert.asked_revision()
    return vierge.close_document(body.discard, revision)

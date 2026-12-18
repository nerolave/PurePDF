"""Routes of step 53: the stamps (« Numéros et tampons »).

* ``POST /api/tampons/stamp`` ``{stamp, pages, revision}``: lay the stamp, one step of undo;
  replies ``document.info()`` with ``stamped`` and ``skipped`` (page numbers from 1).
* ``POST /api/tampons/preview`` ``{stamp, page, pages, zoom, revision}``: the page with the
  stamp, ``{image: "data:image/png;base64,...", fits, in_range}``; the document is unchanged.
"""

from __future__ import annotations

import base64
from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.engine import tampons
from app.routes.document import body_of

router = APIRouter(prefix="/api/tampons")


class Stamp(BaseModel):
    stamp: Any = None
    pages: Any = None
    revision: Any = None


class Preview(BaseModel):
    stamp: Any = None
    page: Any = None
    pages: Any = None
    zoom: Any = 1.0
    revision: Any = None


@router.post("/stamp")
def stamp(body: Stamp = Depends(body_of(Stamp))) -> dict:
    return tampons.stamp(body.stamp, body.pages, body.revision)


@router.post("/preview")
def preview(body: Preview = Depends(body_of(Preview))) -> dict:
    shown = tampons.preview(body.stamp, body.page, body.pages, body.zoom, body.revision)
    return {"image": "data:image/png;base64," + base64.b64encode(shown["png"]).decode("ascii"),
            "fits": shown["fits"], "in_range": shown["in_range"]}

"""Counts of the rail of tasks (step 39).

* ``GET /api/compteurs`` -> ``app.engine.compteurs.counts()``: ``{"redactions": n}``, the
  pending redaction zones of the open document (badge of « Structure »), read without the
  fonts, objects and bookmarks that ``GET /api/structure`` reads.

Read only; the token and the local Host are checked by the server for every ``/api/`` path.
"""

from __future__ import annotations

from fastapi import APIRouter

from app.engine import compteurs

router = APIRouter(prefix="/api/compteurs")


@router.get("")
def get_counts() -> dict:
    return compteurs.counts()

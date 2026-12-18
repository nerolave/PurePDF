"""Route of step 49 under /api/recherche: the search of the bar « Rechercher » (Ctrl+F).

It only reads the document (``app.engine.recherche``). A plain function: FastAPI runs it in its
pool of threads, and the engine holds the lock of the document one page at a time, so the other
calls go on meanwhile.
"""

from __future__ import annotations

from fastapi import APIRouter

from app.engine import recherche

router = APIRouter(prefix="/api/recherche")


@router.get("")
def find(q: str = "", case: bool = False, rev: int | None = None, start: int = 0,
         search: int | None = None) -> dict:
    return recherche.find(q, case, rev, start, search)

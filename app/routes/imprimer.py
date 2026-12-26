"""Routes of the window « Imprimer » (app/static/imprimer.js, app/engine/imprimer.py).

* ``GET /api/imprimer`` -> ``{"direct", "printers", "default"}``; ``direct`` false: no printer to
  talk to here (a Mac), the page prints by the window of the system.
* ``POST /api/imprimer/imprimante`` ``{printer}`` -> its papers, trays, abilities, state and settings.
* ``POST /api/imprimer/proprietes`` ``{printer}`` -> the same after the window of its driver, with
  ``changed``; the answer waits until that window is closed.
* ``POST /api/imprimer/apercu`` ``{settings, side}`` -> the facts of a side and its image.
* ``POST /api/imprimer/start`` ``{settings, output?, overwrite?}``, ``GET /api/imprimer/progress``,
  ``POST /api/imprimer/cancel`` ``{}``: the printing, in a thread.

The settings are checked by the engine. No route prints without the token of the launch, as every
path under ``/api/``.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Body

from app.engine import imprimer
from app.engine.document import DocumentError
from app.routes.document import INVALID_REQUEST

router = APIRouter(prefix="/api/imprimer")


def _object(body: Any, *keys: str) -> dict:
    if not isinstance(body, dict) or not set(body) <= set(keys):
        raise DocumentError("bad_request", INVALID_REQUEST, status=422)
    return body


@router.get("")
def printers() -> dict:
    return imprimer.printers()


@router.post("/imprimante")
def printer(body: Any = Body(None)) -> dict:
    return imprimer.describe(_object(body, "printer").get("printer"))


@router.post("/proprietes")
def properties(body: Any = Body(None)) -> dict:
    return imprimer.properties(_object(body, "printer").get("printer"))


@router.post("/apercu")
def preview(body: Any = Body(None)) -> dict:
    body = _object(body, "settings", "side")
    return imprimer.preview(body.get("settings"), body.get("side", 0))


@router.post("/start")
def start(body: Any = Body(None)) -> dict:
    body = _object(body, "settings", "output", "overwrite")
    return imprimer.start(body.get("settings"), body.get("output"), body.get("overwrite") is True)


@router.get("/progress")
def progress() -> dict:
    return imprimer.progress()


@router.post("/cancel")
def cancel(body: Any = Body(None)) -> dict:
    _object(body)
    return imprimer.cancel()

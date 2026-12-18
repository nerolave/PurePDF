"""Step 52: the copies of rescue left by a tab that ended badly, and the name proposed.

* ``GET /api/secours`` -> ``{"copies": [{"id", "name", "time", "encrypted", "readable"}]}``: the
  copies of other processes whose lock is free (app/engine/secours.py); never the one of a tab
  still alive, nor a path.
* ``POST /api/secours/take {"id", "password"?, "discard"?}`` -> the document, as ``GET
  /api/document``: the copy opened, modified, attached to its path of origin. Refusals:
  ``secours_gone`` (404, taken or thrown already), ``secours_taken`` (409, another tab is on it),
  ``secours_unreadable`` (422), and those of an opening (``unsaved_changes``,
  ``password_required``, ``wrong_password``).
* ``POST /api/secours/throw {"id"}`` -> ``{"copies": [...]}``: the copy removed.
* ``GET /api/secours/name`` -> ``{"name"}``: the name « Enregistrer sous » and « Enregistrer une
  copie » propose (``secours.suggested_name``).

Importing this module starts the thread of the copies (``secours.start``), told the settings of
the view « Options » (step 58: on or off, the interval) by ``options.stored_reglages``.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.engine import secours
from app.routes import options
from app.routes.document import body_of

router = APIRouter(prefix="/api/secours")

secours.configure(options.stored_reglages)
secours.start()


class Take(BaseModel):
    id: str
    password: str | None = None
    discard: bool = False


class Throw(BaseModel):
    id: str


@router.get("")
def list_copies() -> dict:
    return {"copies": secours.orphans()}


@router.post("/take")
def take(body: Take = Depends(body_of(Take))) -> dict:
    return secours.take(body.id, password=body.password, discard=body.discard)


@router.post("/throw")
def throw(body: Throw = Depends(body_of(Throw))) -> dict:
    return {"copies": secours.throw(body.id)}


@router.get("/name")
def name() -> dict:
    return {"name": secours.suggested_name()}

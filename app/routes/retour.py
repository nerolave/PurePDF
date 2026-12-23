"""Routes of step 93 under /api/retour: the window « Retour à l'original ».

Under the guard of ``/api/`` (local address and token), as their neighbours. Every value goes in a
body, never in an address. The work is ``app/engine/retour.py``; the indexes are listed by
``GET /api/biffage/index`` and never written here. The reading and the writing take the place of a
share (``partage.alone``), with the phases and the stop of a biffed copy.

* ``POST /lire`` ``{revision, confirm_unprotect}``: ``{work, suggested, pages, unread, signed}``.
* ``POST /coller`` ``{text}``: ``{work, suggested}`` for a pasted text.
* ``POST /choisir`` ``{work, index, password}``: ``{rows, more, fit, better}``.
* ``POST /convertir`` ``{work, rows}``: ``{text, replaced}``, the pasted text with its true values.
* ``POST /nom`` ``{work}``: the file name proposed.
* ``POST /enregistrer`` ``{work, rows, path, overwrite, confirm_unprotect}``: the copy, and its report.
* ``POST /fermer``: forgets everything.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict

from app.engine import partage, retour
from app.routes.document import body_of

router = APIRouter(prefix="/api/retour")
BAD = "biffage_bad_request"


class _Body(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, hide_input_in_errors=True)


class Read(_Body):
    revision: int
    confirm_unprotect: bool = False


class Pasted(_Body):
    text: str


class Choice(_Body):
    work: str
    index: str
    password: str | None = None


class Named(_Body):
    work: str


class Rows(Named):
    rows: list[str]


class Copy(Rows):
    path: str
    overwrite: bool = False
    confirm_unprotect: bool = False


class Nothing(_Body):
    pass


@router.post("/lire")
def read(body: Read = Depends(body_of(Read, BAD))) -> dict:
    with partage.alone():
        return retour.read(body.revision, body.confirm_unprotect)


@router.post("/coller")
def paste(body: Pasted = Depends(body_of(Pasted, BAD))) -> dict:
    return retour.paste(body.text)


@router.post("/choisir")
def choose(body: Choice = Depends(body_of(Choice, BAD))) -> dict:
    return retour.choose(body.work, body.index, body.password)


@router.post("/convertir")
def convert(body: Rows = Depends(body_of(Rows, BAD))) -> dict:
    return retour.convert(body.work, body.rows)


@router.post("/nom")
def name(body: Named = Depends(body_of(Named, BAD))) -> dict:
    return retour.proposed_name(body.work)


@router.post("/enregistrer")
def save(body: Copy = Depends(body_of(Copy, BAD))) -> dict:
    with partage.alone():
        return retour.save(body.work, body.rows, body.path, body.overwrite, body.confirm_unprotect)


@router.post("/fermer")
def forget(_body: Nothing = Depends(body_of(Nothing, BAD))) -> dict:
    return retour.forget()

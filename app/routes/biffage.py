"""Routes of step 92 under /api/biffage: the window « Biffer le document ».

Under the guard of ``/api/`` (local address and token), as their neighbours. Every value goes in a
body, never in an address. The work itself is ``app/engine/biffage_travail.py``, the indexes
``app/engine/index_biffage.py``. The reading and the writing take the place of a share
(``partage.alone``): their progress is ``GET /api/partage/avancement``, phases ``biffage_lecture``,
``biffage_ecriture`` and ``biffage_relecture``, and ``POST /api/partage/annuler`` stops them
(``share_cancelled``).

* ``POST /chercher`` ``{revision, pages, confirm_unprotect}``: ``{work, suggested, signed, unread}``.
* ``POST /choisir`` ``{work, index, password}``: the rows with the replacements of this index, or at
  random without one. ``POST /ajouter`` ``{work, value}`` and ``POST /remplacer`` ``{work, row, new}``
  give the rows again. ``POST /fermer`` forgets the work.
* ``POST /nom`` ``{work, rows}``: the file name proposed, its values replaced.
* ``POST /enregistrer`` ``{work, rows, path, ...}`` and ``POST /partager`` ``{work, rows, action}``:
  the copy, written or handed over, and its report.
* ``GET /index``; ``POST /index`` ``{name, password, confirmation}``; ``POST /index/renommer``
  ``{id, name}``; ``POST /index/supprimer`` ``{id}``.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict

from app import partage_windows
from app.engine import biffage_travail, index_biffage, partage
from app.engine.document import DocumentError
from app.routes.document import body_of
from app.routes.partage import _HANDS

router = APIRouter(prefix="/api/biffage")
BAD = "biffage_bad_request"


class _Body(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, hide_input_in_errors=True)


class Search(_Body):
    revision: int
    pages: list[int] | None = None
    confirm_unprotect: bool = False


class Choice(_Body):
    work: str
    index: str | None = None
    password: str | None = None


class Value(_Body):
    work: str
    value: str


class Retyped(_Body):
    work: str
    row: str
    new: str


class Rows(_Body):
    work: str
    rows: list[str]


class Copy(Rows):
    path: str
    overwrite: bool = False
    confirm_unprotect: bool = False


class Share(Rows):
    action: str
    confirm_unprotect: bool = False


class NewIndex(_Body):
    name: str
    password: str | None = None
    confirmation: str | None = None


class Named(_Body):
    id: str
    name: str


class Ident(_Body):
    id: str


class Nothing(_Body):
    pass


@router.post("/chercher")
def search(body: Search = Depends(body_of(Search, BAD))) -> dict:
    with partage.alone():
        return biffage_travail.search(body.revision, body.pages, body.confirm_unprotect)


@router.post("/choisir")
def choose(body: Choice = Depends(body_of(Choice, BAD))) -> dict:
    return biffage_travail.choose(body.work, body.index, body.password)


@router.post("/ajouter")
def add(body: Value = Depends(body_of(Value, BAD))) -> dict:
    return biffage_travail.add(body.work, body.value)


@router.post("/remplacer")
def retype(body: Retyped = Depends(body_of(Retyped, BAD))) -> dict:
    return biffage_travail.retype(body.work, body.row, body.new)


@router.post("/nom")
def name(body: Rows = Depends(body_of(Rows, BAD))) -> dict:
    return biffage_travail.proposed_name(body.work, body.rows)


@router.post("/fermer")
def forget(_body: Nothing = Depends(body_of(Nothing, BAD))) -> dict:
    return biffage_travail.forget()


@router.post("/enregistrer")
def save(body: Copy = Depends(body_of(Copy, BAD))) -> dict:
    with partage.alone():
        return biffage_travail.save(body.work, body.rows, body.path, body.overwrite, body.confirm_unprotect)


@router.post("/partager")
def share(body: Share = Depends(body_of(Share, BAD))) -> dict:
    """The copy handed over as by « Partager »; the reply never says where it is."""
    if body.action not in ("application", "mail", "copier", "dossier"):
        raise DocumentError("share_bad_request", "unknown action", status=422)
    able, refusal, hand = _HANDS[body.action]
    with partage.alone():
        if not able():
            raise DocumentError(refusal, "this PC has no program for it", status=409)
        made = biffage_travail.share(body.work, body.rows, body.confirm_unprotect)
        try:
            hand(made)
        except partage_windows.HandError as error:
            raise DocumentError("share_refused", str(error), status=409) from error
    return {k: v for k, v in made.items() if k != "path"}


@router.get("/index")
def indexes() -> dict:
    return {"indexes": index_biffage.listed()}


@router.post("/index")
def create(body: NewIndex = Depends(body_of(NewIndex, BAD))) -> dict:
    if (body.password or "") != (body.confirmation or ""):
        raise DocumentError("biffage_password_mismatch", "the two passwords differ", status=422)
    made = index_biffage.create(body.name, body.password or None)
    return {"id": made.ident, "indexes": index_biffage.listed()}


@router.post("/index/renommer")
def rename(body: Named = Depends(body_of(Named, BAD))) -> dict:
    index_biffage.rename(body.id, body.name)
    return {"indexes": index_biffage.listed()}


@router.post("/index/supprimer")
def delete(body: Ident = Depends(body_of(Ident, BAD))) -> dict:
    index_biffage.delete(body.id)
    return {"indexes": index_biffage.listed()}

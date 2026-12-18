"""Routes of the update from GitHub (step 77); the work is done by ``app.mise_a_jour``.

All under ``/api/mise-a-jour`` (token and local Host checked by the server). Each answer is the
state of ``mise_a_jour.status``: ``{current, phase, release, progress, error, searching, search,
install, auto, shown}``. Nothing here waits for the network: a reading or a download runs in a
thread of its own and the page reads the state again.

* ``GET``: the state.
* ``POST /auto``: the automatic reading, after the opening, at most once a day and only when the
  option allows it (``mise_a_jour.start_auto``).
* ``POST /rechercher``: the reading asked in « À propos ».
* ``POST /plus-tard``, ``POST /ignorer``: « Plus tard », « Ignorer cette version ».
* ``POST /telecharger``, ``POST /annuler``: « Mettre à jour », « Annuler ».
* ``POST /installer`` ``{"quand": "fermeture" | "maintenant" | null}``: the installation asked,
  done by the window once it closed (``mise_a_jour.install_after_closing``).
* ``POST /documents`` ``{"paths": [...]}``: the documents open in the window, told by the host page
  while an installation is asked, opened again after it.
* ``POST /rouvrir``: ``{"paths": [...]}``, the documents to open again after an update, given once.
* ``GET /option``, ``PUT /option`` ``{"auto": bool}``: the box « Rechercher les mises à jour chaque
  jour » of the view « À propos ».

A body refused gives ``update_bad_request`` (422); a state that cannot be written gives
``update_write_failed`` (422). No path, version or address is ever written to a log.
"""

from __future__ import annotations

import json

from fastapi import APIRouter, Depends, Request

from app import mise_a_jour
from app.engine.document import DocumentError

router = APIRouter(prefix="/api/mise-a-jour")


def _status() -> dict:
    return mise_a_jour.status(mise_a_jour.SOURCE)


async def _body(request: Request) -> dict:
    try:
        body = json.loads(await request.body() or b"null")
    except (ValueError, RecursionError):
        body = None
    if not isinstance(body, dict):
        raise DocumentError("update_bad_request", "the body must be a JSON object", status=422)
    return body


async def _nothing(request: Request) -> None:
    """Dependency of the routes that take no body (defect B15): nothing, or the empty object the
    page sends; any other body, one that is not UTF-8 included, gets the coded refusal."""
    raw = await request.body()
    if raw and await _body(request) != {}:
        raise DocumentError("update_bad_request", "the body must be empty or {}", status=422)


def _written(fn, *args):
    try:
        return fn(*args)
    except OSError as error:
        raise DocumentError("update_write_failed", type(error).__name__, status=422) from error


@router.get("")
def get_status() -> dict:
    return _written(_status)


@router.post("/auto", dependencies=[Depends(_nothing)])
def post_auto() -> dict:
    _written(mise_a_jour.start_auto, mise_a_jour.SOURCE)
    return _written(_status)


@router.post("/rechercher", dependencies=[Depends(_nothing)])
def post_search() -> dict:
    mise_a_jour.start_search(mise_a_jour.SOURCE)
    return _written(_status)


@router.post("/plus-tard", dependencies=[Depends(_nothing)])
def post_later() -> dict:
    _written(mise_a_jour.later, mise_a_jour.SOURCE)
    return _written(_status)


@router.post("/ignorer", dependencies=[Depends(_nothing)])
def post_ignore() -> dict:
    _written(mise_a_jour.ignore, mise_a_jour.SOURCE)
    return _written(_status)


@router.post("/telecharger", dependencies=[Depends(_nothing)])
def post_download() -> dict:
    mise_a_jour.start_download(mise_a_jour.SOURCE)
    return _written(_status)


@router.post("/annuler", dependencies=[Depends(_nothing)])
def post_cancel() -> dict:
    _written(mise_a_jour.cancel_download, mise_a_jour.SOURCE)
    return _written(_status)


@router.post("/installer")
async def post_install(request: Request) -> dict:
    body = await _body(request)
    when = body.get("quand")
    if set(body) != {"quand"} or when not in ("fermeture", "maintenant", None):
        raise DocumentError("update_bad_request", 'the body must be {"quand": "fermeture" | "maintenant" | null}',
                            status=422)
    if not _written(mise_a_jour.ask_install, when):
        raise DocumentError("update_not_ready", "no installer ready", status=409)
    return _written(_status)


@router.post("/documents")
async def post_documents(request: Request) -> dict:
    body = await _body(request)
    paths = body.get("paths")
    if set(body) != {"paths"} or not isinstance(paths, list) or not all(isinstance(p, str) for p in paths):
        raise DocumentError("update_bad_request", 'the body must be {"paths": [...]}', status=422)
    _written(mise_a_jour.tell_documents, paths)
    return {"told": True}


@router.post("/rouvrir", dependencies=[Depends(_nothing)])
def post_reopen() -> dict:
    return {"paths": _written(mise_a_jour.take_reopen)}


@router.get("/option")
def get_option() -> dict:
    return {"auto": mise_a_jour.auto_enabled()}


@router.put("/option")
async def put_option(request: Request) -> dict:
    body = await _body(request)
    if set(body) != {"auto"} or not isinstance(body["auto"], bool):
        raise DocumentError("update_bad_request", 'the body must be {"auto": true | false}', status=422)
    _written(mise_a_jour.set_auto, body["auto"])
    return {"auto": mise_a_jour.auto_enabled()}

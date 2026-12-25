"""Routes of the optional readers of tables; the work is done by ``app.engine.ia`` and ``ia_pieces``.

All under ``/api/ia`` (token and local Host checked by the server). Nothing here waits for the network
nor for a model: an installation or a reading runs in a thread of its own, and the page asks its state.

* ``GET``: the two modes, installed or not (``ia_pieces.status``).
* ``POST /installer``, ``POST /annuler-installation``, ``POST /desinstaller`` ``{"mode"}``, ``mode`` being
  ``rapide`` or ``poussee``: the same state. ``/installer`` is the only one that reaches the network.
* ``POST /lire`` ``{"mode", "page", "rect", "revision"}``: read the table of ``rect`` (``[x0, y0, x1, y1]`` in
  points of the page as displayed; pages from 1; ``revision`` may be null). The state of the reading
  (``ia.state``).
* ``POST /reperer`` ``{"page", "revision"}``: the tables of a page, by the finder of ``poussee``.
* ``GET /lecture``, ``POST /arreter``: the state of the reading, its end.
* ``POST /ecrire`` ``{"page", "rect", "rows", "places", "revision"}``: put the table, read again by the user, in the
  text of the scan (``ia_ecrire.write``); ``rows`` holds texts, null for the rest of a merged cell. ``{info, words}``.
* ``POST /csv`` ``{"rows", "path"}``: written at ``path``, ``{path}``; the file itself when ``path`` is null.

A refusal carries a code: ``ia_bad_request``, ``ia_unavailable``, ``ia_not_installed``, ``ia_busy``,
``ia_in_use``, ``ia_write_failed``, ``ia_visible_text``, ``ia_pending_redaction``, ``ia_not_written``, those of the
document (``no_document``, ``no_such_page``, ``stale_revision``). A reading that fails says it in its state, by ``error``.
"""

from __future__ import annotations

import json

from fastapi import APIRouter, Request, Response
from fastapi.concurrency import run_in_threadpool

from app.engine import ia, ia_ecrire, ia_pieces
from app.engine.document import DocumentError

router = APIRouter(prefix="/api/ia")


async def _body(request: Request, *names: str) -> dict:
    """The JSON object of the request, with these names and no other."""
    try:
        body = json.loads(await request.body() or b"{}")
    except (ValueError, RecursionError):
        body = None
    if not isinstance(body, dict) or set(body) != set(names):
        raise DocumentError("ia_bad_request", "the body must hold " + ", ".join(names or ("nothing",)), status=422)
    if "mode" in names and body["mode"] not in ("rapide", "poussee"):
        raise DocumentError("ia_bad_request", 'mode must be "rapide" or "poussee"', status=422)
    return body


def _available() -> None:
    if ia_pieces.reason() is not None:
        raise DocumentError("ia_unavailable", "not on this system", status=409)


async def _done(fn, *args) -> dict:
    """``fn`` off the loop of the server, then the state of the modes."""
    def run() -> dict:
        try:
            fn(*args)
            return ia_pieces.status()
        except OSError as error:
            raise DocumentError("ia_write_failed", type(error).__name__, status=422) from error
    return await run_in_threadpool(run)


@router.get("")
def get_status() -> dict:
    return ia_pieces.status()


@router.post("/installer")
async def post_install(request: Request) -> dict:
    body = await _body(request, "mode")
    _available()
    return await _done(ia_pieces.start_install, body["mode"])


@router.post("/annuler-installation")
async def post_cancel_install(request: Request) -> dict:
    body = await _body(request, "mode")
    return await _done(ia_pieces.cancel_install, body["mode"])


@router.post("/desinstaller")
async def post_remove(request: Request) -> dict:
    body = await _body(request, "mode")
    _available()
    return await _done(ia.remove, body["mode"])


@router.post("/lire")
async def post_read(request: Request) -> dict:
    body = await _body(request, "mode", "page", "rect", "revision")
    _available()
    return await run_in_threadpool(ia.start, "lecture", body["mode"], body["page"], body["rect"], body["revision"])


@router.post("/reperer")
async def post_find(request: Request) -> dict:
    body = await _body(request, "page", "revision")
    _available()
    return await run_in_threadpool(ia.start, "reperage", "poussee", body["page"], None, body["revision"])


@router.get("/lecture")
def get_reading() -> dict:
    return ia.state()


@router.post("/arreter")
async def post_stop(request: Request) -> dict:
    await _body(request)
    await run_in_threadpool(ia.cancel)
    return ia.state()


@router.post("/ecrire")
async def post_write(request: Request) -> dict:
    body = await _body(request, "page", "rect", "rows", "places", "revision")
    return await run_in_threadpool(ia_ecrire.write, body["page"], body["rect"], body["rows"], body["places"], body["revision"])


@router.post("/csv")
async def post_csv(request: Request):
    body = await _body(request, "rows", "path")
    if body["path"] is not None:
        return await run_in_threadpool(ia_ecrire.save_csv, body["rows"], body["path"])
    return Response(await run_in_threadpool(ia_ecrire.csv, body["rows"]), media_type="text/csv; charset=utf-8")

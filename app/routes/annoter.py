"""Routes of step 88 under /api/annoter/: highlight, strike out, comment, private notes.

``app.engine.annoter`` says what each call takes and gives. Every change answers
``document.info()`` with ``created``, the ids of the annotations made ([] for the other calls).

* ``GET  /list?rev=``                     the annotations of the document
* ``POST /highlight``  ``{parts, color?, revision?}``
* ``POST /strike``     ``{parts, color?, revision?}``
* ``POST /comment``    ``{text, parts | point, password?, revision?}``: with a password, a private note
* ``POST /change``     ``{id, color?, text?, password?, revision?}``
* ``POST /remove``     ``{ids, comment_only?, revision?}``
* ``POST /private/open`` ``{password}``   the texts this password opens; nothing is kept
* ``POST /mark`` -> ``{mark}``; ``GET /mark/<n>`` -> ``{ids, changed}``; ``POST /mark/<n>/drop``
* ``GET``, ``PUT /settings``: the name of the author and the names of the colours, kept in
  ``annotations.json`` beside the preferences.
* ``GET /api/document/page/<n>/print.png``: a page without the icons of its comments. Under the
  prefix of the page images, the only one whose token may be in the address (server.py).

A password only ever comes in the body of a POST: no address, no log and no reply carries it.
The author is the one of the settings, never one a caller gives.
"""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Body
from fastapi.responses import JSONResponse, Response

from app.engine import annoter, document
from app.engine.document import DocumentError, replace_flushed
from app.routes import options
from app.routes.preferences import preferences_path

router = APIRouter()
PREFIX = "/api/annoter"
NO_STORE = {"Cache-Control": "no-store"}

STORE_NAME = "annotations.json"
NAMES = {"yellow": "À retenir", "green": "Définition", "pink": "À revoir"}   # blue has none
MAX_NAME = 40


# ---- the settings ---------------------------------------------------------------------------

def store_path() -> Path:
    return preferences_path().parent / STORE_NAME


def _clean(data: Any) -> dict:
    """The settings stored, every missing or invalid one replaced by its default. The author by
    default is the name of the Windows session, as in the other PDF editors; the pane shows it."""
    data = data if isinstance(data, dict) else {}
    names = data.get("names") if isinstance(data.get("names"), dict) else {}
    author = data.get("author")
    if not isinstance(author, str):
        author = os.environ.get("USERNAME") or os.environ.get("USER") or ""
    return {"author": annoter.clean_author(author),
            "names": {k: _name(names.get(k)) or default for k, default in NAMES.items()}}


def _name(value: Any) -> str:
    return annoter.clean_author(value)[:MAX_NAME].strip() if isinstance(value, str) else ""


def _raw() -> Any:
    try:
        return json.loads(store_path().read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError):
        return {}


def settings() -> dict:
    return _clean(_raw())


def change_settings(values: dict) -> dict:
    """Set ``author`` or some of ``names``; an empty name gives the default back."""
    if not values or set(values) - {"author", "names"}:
        raise DocumentError("invalid_input", "the body holds author, names or both")
    names = values.get("names", {})
    if not isinstance(names, dict) or set(names) - set(NAMES) or \
            not all(isinstance(v, str) for v in names.values()):
        raise DocumentError("invalid_input", "names holds yellow, green or pink")
    if not isinstance(values.get("author", ""), str):
        raise DocumentError("invalid_input", "author must be a string")
    path = store_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with options._locked():   # every tab of the window is a process of its own
            stored = _raw()
            stored = stored if isinstance(stored, dict) else {}
            if "author" in values:
                stored["author"] = annoter.clean_author(values["author"])
            kept = stored["names"] if isinstance(stored.get("names"), dict) else {}
            stored["names"] = {**kept, **{k: _name(v) for k, v in names.items()}}
            fd, temp = tempfile.mkstemp(prefix=".annotations-", suffix=".tmp", dir=path.parent)
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as handle:
                    json.dump(stored, handle, ensure_ascii=False)
                replace_flushed(temp, path)
            except BaseException:
                Path(temp).unlink(missing_ok=True)
                raise
    except OSError as error:
        raise DocumentError("annoter_settings_failed",
                            f"the settings could not be written (error {error.errno})", status=422) from error
    return _clean(stored)


# ---- the routes -----------------------------------------------------------------------------

def _body(body: Any) -> dict:
    if not isinstance(body, dict):
        raise DocumentError("invalid_input", "the body must be a JSON object")
    return body


def _done(created: list[str] | None = None) -> dict:
    return {**document.info(), "created": created or []}


@router.get(PREFIX + "/list")
def listing(rev: int | None = None) -> JSONResponse:
    return JSONResponse(annoter.listing(rev), headers=NO_STORE)


@router.post(PREFIX + "/highlight")
def highlight(body: Any = Body(None)) -> dict:
    b = _body(body)
    return _done(annoter.highlight(b.get("parts"), b.get("color"), b.get("revision"), settings()["author"]))


@router.post(PREFIX + "/strike")
def strike(body: Any = Body(None)) -> dict:
    b = _body(body)
    return _done(annoter.strike(b.get("parts"), b.get("color"), b.get("revision"), settings()["author"]))


@router.post(PREFIX + "/comment")
def comment(body: Any = Body(None)) -> dict:
    b = _body(body)
    return _done(annoter.comment(b.get("text"), b.get("revision"), b.get("parts"), b.get("point"),
                                 settings()["author"], b.get("password")))


@router.post(PREFIX + "/change")
def change(body: Any = Body(None)) -> dict:
    b = _body(body)
    annoter.change(b.get("id"), b.get("revision"), b.get("color"), b.get("text"), b.get("password"))
    return _done()


@router.post(PREFIX + "/remove")
def remove(body: Any = Body(None)) -> dict:
    b = _body(body)
    annoter.remove(b.get("ids"), b.get("revision"), b.get("comment_only") is True)
    return _done()


@router.post(PREFIX + "/private/open")
def open_private(body: Any = Body(None)) -> JSONResponse:
    return JSONResponse(annoter.open_private(_body(body).get("password"), _body(body).get("ids")), headers=NO_STORE)


@router.post(PREFIX + "/mark")
def mark() -> dict:
    return {"mark": annoter.mark()}


@router.get(PREFIX + "/mark/{value}")
def since(value: int) -> dict:
    return annoter.since(value)


@router.post(PREFIX + "/mark/{value}/drop")
def drop(value: int, body: Any = Body(None)) -> dict:
    annoter.drop(value, _body(body if body is not None else {}).get("revision"))
    return _done()


@router.get(PREFIX + "/settings")
def get_settings() -> dict:
    return settings()


@router.put(PREFIX + "/settings")
@router.post(PREFIX + "/settings")
def set_settings(body: Any = Body(None)) -> dict:
    return change_settings(_body(body))


@router.get("/api/document/page/{page_no}/print.png")
def print_png(page_no: int, zoom: float = 1.0, rev: int | None = None) -> Response:
    return Response(annoter.print_png(page_no, zoom, rev), media_type="image/png", headers=NO_STORE)

"""Step 68: the JavaScript of the document shown, analysed, allowed or blocked (app/engine/javascript.py).

* ``GET /api/javascript`` -> ``{"javascript", "scripts", "counts", "dangerous", "allowed",
  "remembered", "default", "open_id", "messages"}``. ``javascript``: the file holds a script the
  Editor does not apply itself (``overlay.has_javascript``, the notice of step 08); ``scripts``:
  each script read without running it; ``allowed``: the choice of this opening, decided at the
  first reading: allowed when the content of the file was allowed before (``remembered``), or
  by the default of « Options » for a file without a script of output nor a suspect one; else
  blocked. ``messages``: what the scripts said since the last reading (alerts, outputs refused,
  errors), each given once. ``calculations`` (step 69): ``[{"result", "inputs"}]``, the fields
  each calculation fills and reads, read without running anything, for the frames of the form; with
  ``text``, ``known``, ``usual``, ``page``, ``rect``, ``hidden``, ``code`` and ``cut`` (step 87,
  ``described_calculations``) for the section « Calculs » of the task « Formulaire ».
* ``POST /api/javascript`` ``{"allowed": true | false, "confirm": bool, "open_id": id}``: the choice
  of the user (``open_id``, optional: the document it was made on, else ``javascript_other_document``)
  for this opening, kept for the content of the file. Allowing a file with a script of output or
  a suspect one needs ``confirm`` (the page sends it from « Détails » only), else
  ``javascript_confirm`` (409). A file that hides a script in an action not of type JavaScript is
  never allowed (``javascript_stray``, 409; step 69). Allowed, every calculation runs at once, one step of the history
  when a value changes.
* ``GET /api/javascript/defaut`` -> ``{"defaut": "bloque" | "autorise"}``; ``PUT`` (``POST`` too)
  sets it; anything else is ``javascript_bad_request`` (422).

The store is ``javascript.json`` in the folder of the preferences (next to ``options.json``),
held by the lock of app/routes/options.py, written through a temporary file then a
replacement::

    {"defaut": "bloque", "autorises": ["<sha256 of the content of a file>", ...]}

A file is known by the SHA-256 of its content: a file changed by another program is another
content, and asks again. A save by the Editor of a file allowed keeps it allowed (the new content
is added at the next reading), as long as it holds no script the choice was not given for: pages
of another PDF inserted, replaced or merged block the JavaScript again (``javascript.allowed``),
so the banner asks and that content is never remembered as allowed.
"""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Body
from fastapi.responses import JSONResponse

from app.engine import document, javascript, overlay
from app.engine.document import DocumentError, replace_flushed
from app.routes import options

router = APIRouter(prefix="/api/javascript")

STORE_NAME = "javascript.json"
DEFAULTS = ("bloque", "autorise")
MAX_REMEMBERED = 500


def store_path() -> Path:
    return options.store_path().parent / STORE_NAME


def _raw() -> dict:
    try:
        data = json.loads(store_path().read_text(encoding="utf-8-sig"))
    except (OSError, ValueError, RecursionError):
        return {}
    return data if isinstance(data, dict) else {}


def _clean(data: dict) -> dict:
    default = data.get("defaut") if data.get("defaut") in DEFAULTS else "bloque"
    known = data.get("autorises")
    known = [k for k in known if isinstance(k, str) and len(k) == 64] if isinstance(known, list) else []
    return {"defaut": default, "autorises": known[-MAX_REMEMBERED:]}


def read() -> dict:
    if not store_path().is_file():
        return _clean({})
    with options._locked(read=True):
        return _clean(_raw())


def _change(fn) -> dict:
    try:
        store_path().parent.mkdir(parents=True, exist_ok=True)
    except OSError as error:
        raise options._write_error(error) from error
    with options._locked():
        data = _clean(_raw())
        fn(data)
        data = _clean(data)
        path = store_path()
        try:
            fd, temp = tempfile.mkstemp(prefix=".javascript-", suffix=".tmp", dir=path.parent)
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as handle:
                    json.dump(data, handle)
                replace_flushed(temp, path)
            except BaseException:
                Path(temp).unlink(missing_ok=True)
                raise
        except OSError as error:
            raise options._write_error(error) from error
        return data


def _remember(digest: str | None, value: bool) -> None:
    if not digest:
        return
    known = digest in read()["autorises"]
    if value == known:
        return

    def edit(data: dict) -> None:
        rest = [k for k in data["autorises"] if k != digest]
        data["autorises"] = rest + [digest] if value else rest

    _change(edit)


def _digest() -> str | None:
    data = document.source()
    return hashlib.sha256(data).hexdigest() if data else None


def _state(doc, digest: str | None) -> dict:
    open_id = overlay.open_id(doc)
    scripts = javascript.analyse(doc)
    has = overlay.has_javascript(doc)
    danger = javascript.dangerous(scripts)
    store = read()
    remembered = bool(digest and digest in store["autorises"])
    now = javascript.allowed(open_id, doc)  # False once a script came that was not allowed
    if now is None:
        now = bool(has and (remembered or (store["defaut"] == "autorise" and not danger)))
        javascript.choose(open_id, now, doc)
    elif now and not remembered and has:
        _remember(digest, True)  # saved by the Editor: the new content stays allowed
        remembered = True
    return {"javascript": has, "scripts": [{k: v for k, v in s.items() if k != "key"} for s in scripts],
            "counts": javascript.counts(scripts), "dangerous": danger, "allowed": now,
            "remembered": remembered, "default": store["defaut"], "open_id": open_id,
            # step 69, point 8: the fields each calculation fills and reads, for the frames
            "calculations": javascript.described_calculations(doc),
            "stray": javascript.has_stray(doc)}  # step 69, B15: never allowed


class _Reply(JSONResponse):
    """JSON in ASCII: a name or a script may hold half a pair of UTF-16, which no UTF-8 reply can
    write; GET /api/javascript failed on it, so its banner never opened (step 87)."""

    def render(self, content: Any) -> bytes:
        return json.dumps(content, allow_nan=False, separators=(",", ":")).encode("ascii")


@router.get("", response_class=_Reply)
def get_state() -> dict:
    digest = _digest()
    with document.locked() as doc:
        state = _state(doc, digest)
        state["messages"] = javascript.take_messages()
        return state


@router.post("", response_class=_Reply)
def set_state(body: Any = Body(None)) -> dict:
    if not isinstance(body, dict) or not isinstance(body.get("allowed"), bool) \
            or not isinstance(body.get("confirm", False), bool) or set(body) - {"allowed", "confirm", "open_id"}:
        raise DocumentError("javascript_bad_request", 'the body must be {"allowed": true | false}',
                            status=422)
    value = body["allowed"]
    digest = _digest()
    with document.locked() as doc:
        if "open_id" in body and body["open_id"] != overlay.open_id(doc):
            # step 87: the choice was made on what the page showed of another document
            raise DocumentError("javascript_other_document", "this choice was made for another document",
                                status=409)
        scripts = javascript.analyse(doc)
        if value and javascript.has_stray(doc):  # step 69, B02 and B03: never allowed
            raise DocumentError("javascript_stray", "this file hides a script in an action not of "
                                "type JavaScript, which MuPDF would run: its JavaScript is never "
                                "enabled", status=409)
        if value and javascript.dangerous(scripts) and not body.get("confirm"):
            raise DocumentError("javascript_confirm", "this file has a script of output or a suspect "
                                "one: read the details first", status=409)
        open_id = overlay.open_id(doc)
        javascript.choose(open_id, value, doc)
        _remember(digest, value)
        if value:
            copy = document.copy_of(doc)
            try:
                changed = javascript.activate_calculations(copy)
            finally:
                copy.close()
            javascript.take_messages()  # said again by the run on the document itself
            if changed:
                document.apply("javascript_calculate", javascript.activate_calculations,
                               label="Calculs du formulaire")
            else:
                javascript.activate(doc)
        else:
            javascript.deactivate(doc)
    with document.locked() as doc:
        state = _state(doc, digest)
    return {**state, "info": document.info()}


@router.get("/defaut")
def get_default() -> dict:
    return {"defaut": read()["defaut"]}


@router.put("/defaut")
@router.post("/defaut")
def set_default(body: Any = Body(None)) -> dict:
    if not isinstance(body, dict) or set(body) != {"defaut"} or body["defaut"] not in DEFAULTS:
        raise DocumentError("javascript_bad_request", 'the body must be {"defaut": "bloque" | "autorise"}',
                            status=422)

    def edit(data: dict) -> None:
        data["defaut"] = body["defaut"]

    return {"defaut": _change(edit)["defaut"]}

"""Preferences of the user (step 09): the theme of the interface, kept between launches.

The port of the local server changes at every launch, so the page cannot keep the
theme in its own storage: the server keeps it in ``%APPDATA%\\EditeurPDF\\preferences.json``
(``EDITEUR_PDF_PREFERENCES``, a full path, replaces it; the tests always set it).

* ``GET /api/preferences`` -> ``{"theme": "clair" | "sombre"}``; a missing or
  unreadable file gives the default, ``clair``, without error.
* ``PUT /api/preferences`` (``POST`` too) accepts only ``{"theme": "clair" | "sombre"}``;
  anything else is refused with the code ``preferences_bad_request`` (422), which the
  page translates. The file is written to a temporary file, then replaced.

The token and the local Host are checked by the server for every ``/api/`` path.
"""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

from fastapi import APIRouter, Depends, Request

from app.engine.document import DocumentError, replace_flushed

router = APIRouter(prefix="/api/preferences")

THEMES = ("clair", "sombre")
DEFAULT = {"theme": "clair"}


def preferences_path() -> Path:
    override = os.environ.get("EDITEUR_PDF_PREFERENCES")
    if override:
        return Path(override)
    base = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
    return Path(base) / "EditeurPDF" / "preferences.json"


def read() -> dict:
    """The stored preferences, every unknown or invalid value replaced by its default."""
    try:
        data = json.loads(preferences_path().read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError):  # RecursionError: JSON nested too deep
        return dict(DEFAULT)
    theme = data.get("theme") if isinstance(data, dict) else None
    return {"theme": theme if theme in THEMES else DEFAULT["theme"]}


def write(prefs: dict) -> None:
    """Write through a temporary file of the same folder, then replace: never half a file."""
    path = preferences_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, temp = tempfile.mkstemp(prefix=".preferences-", suffix=".tmp", dir=path.parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(prefs, handle, ensure_ascii=False)
            replace_flushed(temp, path)
        except BaseException:
            Path(temp).unlink(missing_ok=True)
            raise
    except OSError as error:
        raise DocumentError("preferences_write_failed", str(error), status=422) from error


async def _body(request: Request) -> dict:
    try:
        body = json.loads(await request.body() or b"null")
    except (ValueError, RecursionError):  # RecursionError: JSON nested too deep
        body = None
    if not isinstance(body, dict) or set(body) != {"theme"} or body["theme"] not in THEMES:
        raise DocumentError("preferences_bad_request",
                            'the body must be {"theme": "clair" | "sombre"}', status=422)
    return body


@router.get("")
def get_preferences() -> dict:
    return read()


@router.put("")
@router.post("")
def set_preferences(body: dict = Depends(_body)) -> dict:
    prefs = {**read(), "theme": body["theme"]}
    write(prefs)
    return prefs

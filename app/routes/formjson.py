"""Routes of step 63: the values of the form shown, exported to or imported from a JSON file.

Bodies are read as plain JSON objects and checked by the engine (``app/engine/formjson.py``).
``import-path`` reads a file chosen by the native dialog, ``import-file`` one sent by the page
(the browser stand-in of that dialog).
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Body, File, UploadFile

from app.engine import formjson
from app.engine.document import DocumentError
from app.routes.document import INVALID_REQUEST

router = APIRouter(prefix="/api/formjson")


def _object(body: Any) -> dict:
    if not isinstance(body, dict):
        raise DocumentError("bad_request", INVALID_REQUEST, status=422)
    return body


@router.get("/summary")
def summary() -> dict:
    """``{fields}``: how many fields the document shown carries."""
    return formjson.summary()


@router.post("/export")
def export(body: Any = Body(None)) -> dict:
    """``{path, overwrite?}`` -> ``{path, fields}``."""
    body = _object(body)
    return formjson.export(body.get("path"), overwrite=body.get("overwrite") is True)


@router.post("/import-path")
def import_path(body: Any = Body(None)) -> dict:
    """``{path}`` -> ``{filled, skipped, info}``."""
    return formjson.import_path(_object(body).get("path"))


@router.post("/import-file")
def import_file(file: UploadFile = File(...)) -> dict:
    return formjson.import_data(file.file.read(formjson.MAX_FILE_BYTES + 1))

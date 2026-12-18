"""Routes of step 19 under /api/textlayer/: the texts of the editor that stay editable.

Every body is read as plain JSON and checked by the engine (``app.engine.textlayer``):
an invalid input gets a coded DocumentError, never a 500. Writes go through
``document.apply`` with a French label; ``hidden`` only reads (a copy of the page).
"""

from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, Body

from app.engine import textlayer
from app.engine.document import DocumentError

router = APIRouter(prefix="/api/textlayer")


def _body(body: Any) -> dict:
    if not isinstance(body, dict):
        raise DocumentError("invalid_input", "the body must be a JSON object")
    try:
        json.dumps(body, ensure_ascii=False).encode("utf-8")
    except UnicodeEncodeError:
        raise DocumentError("invalid_input", "the body holds a string that is not valid Unicode") from None
    return body


@router.post("/list")
def list_objects(body: Any = Body(None)) -> dict:
    return textlayer.list_objects(_body(body if body is not None else {}).get("page"))


@router.post("/add")
def add(body: Any = Body(None)) -> dict:
    return textlayer.add(_body(body))


@router.post("/edit")
def edit(body: Any = Body(None)) -> dict:
    return textlayer.edit(_body(body))


@router.post("/move")
def move(body: Any = Body(None)) -> dict:
    return textlayer.move(_body(body))


@router.post("/delete")
def delete(body: Any = Body(None)) -> dict:
    return textlayer.delete(_body(body))


@router.post("/hidden")
def hidden(body: Any = Body(None)) -> dict:
    return textlayer.hidden_image(_body(body))

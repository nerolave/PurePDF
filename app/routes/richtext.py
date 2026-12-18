"""Routes of step 07 under /api/richtext/: analysis of a page, edit of a block or a line,
insertion of a formatted text.

Bodies are read as plain JSON and checked by the engine: every invalid input gets a
coded ``richtext_...`` DocumentError (422, or 409 for a stale revision or a refused
block), never a 500.
"""

from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, Body

from app.engine import richtext, textlayer
from app.engine.document import DocumentError

router = APIRouter(prefix="/api/richtext")


def _body(body: Any) -> dict:
    if not isinstance(body, dict):
        raise DocumentError("richtext_bad_request", "the body must be a JSON object", status=422)
    try:
        json.dumps(body, ensure_ascii=False).encode("utf-8")
    except UnicodeEncodeError:
        raise DocumentError("richtext_control_char", "the body holds a string that is not valid Unicode",
                            status=422) from None
    return body


@router.post("/analyze")
def analyze(body: Any = Body(None)) -> dict:
    return richtext.analyze(_body(body).get("page"))


@router.post("/write")
def write(body: Any = Body(None)) -> dict:
    b = _body(body)
    # A text of the editor (step 19) is retouched with the tool Texte only: the lines this
    # edit erases (their bands, as richtext.edit chooses them) must not touch one.
    def zones(doc, page_no):
        mode = b.get("mode", "paragraphe")
        if mode not in ("paragraphe", "ligne"):
            return []
        chosen, _parent = richtext._select(richtext._analysis(doc[page_no]), richtext._check_rects(b.get("lines")),
                                           mode)
        return [r for ln in chosen for r in (ln.rect(), richtext._band(ln))]

    textlayer.refuse_editor_text(b.get("page"), b.get("revision"), zones)
    return richtext.edit(b.get("page"), b.get("lines"), b.get("passages"), align=b.get("align"),
                         line_height=b.get("line_height"), revision=b.get("revision"),
                         mode=b.get("mode", "paragraphe"))


@router.post("/insert")
def insert(body: Any = Body(None)) -> dict:
    b = _body(body)
    return richtext.insert(b.get("page"), b.get("x"), b.get("y"), b.get("text"), b.get("font"),
                           b.get("size"), b.get("color"), bold=b.get("bold"), italic=b.get("italic"),
                           underline=b.get("underline"), align=b.get("align"),
                           line_height=b.get("line_height"), strike=b.get("strike"),
                           highlight=b.get("highlight"))

"""Routes of the text correction (step 04): locate a word, replace it.

Bodies are read as plain JSON objects and checked by the engine, so that every
refusal carries a ``textedit_...`` code the page translates (a validation error of
FastAPI would carry none).
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Body

from app.engine import ocr, structure, textedit, textlayer
from app.engine.document import DocumentError

router = APIRouter(prefix="/api/textedit")


def _object(body: Any) -> dict:
    if not isinstance(body, dict):
        raise DocumentError("textedit_bad_request", "the body must be a JSON object", status=422)
    return body


@router.post("/locate")
def locate(body: Any = Body(None)) -> dict:
    """``{page, points: [[x, y]] or [[x, y], [x2, y2]]}`` -> the selection."""
    body = _object(body)
    found = textedit.locate(body.get("page"), body.get("points"))
    # A scan word is corrected by step 05 (see replace): the panel shows the font, size
    # and colour that correction writes, not those of the invisible text layer.
    scan = ocr.scan_description(body.get("page"), body.get("points"))
    if scan:
        found.update({k: v for k, v in scan.items() if v is not None})
    return found


@router.post("/replace")
def replace(body: Any = Body(None)) -> dict:
    """``{page, points, text, revision}`` -> the result and ``info`` of the document."""
    body = _object(body)
    # A text of the editor (step 19) is retouched with the tool Texte only: the zone this
    # correction erases (the band of the chosen words) must not touch one.
    def zones(doc, page_no):
        sel = textedit._select(doc[page_no], textedit.check_points(body.get("points")))
        return [sel.rect, textedit._band(sel)]

    textlayer.refuse_editor_text(body.get("page"), body.get("revision"), zones)
    # A word of an invisible text layer over a scan: this tool would write the new
    # word over the image and leave the old one in its pixels (step 05 fixes it).
    if ocr.scan_word(body.get("page"), body.get("points"))["scan"]:
        raise DocumentError(structure.SCAN_WORD_REFUSAL, "a scan word is corrected by /api/ocr/fix",
                            status=409)
    return textedit.replace(body.get("page"), body.get("points"), body.get("text"),
                            body.get("revision"))

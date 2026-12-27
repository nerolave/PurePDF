"""Routes of the scans (step 05): languages, recognise the text, correct a word.

Bodies are read as plain JSON objects and checked by the engine, so that every
refusal carries an ``ocr_...`` code the page translates.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Body

from app.engine import ocr, textedit, textlayer
from app.engine.document import DocumentError

router = APIRouter(prefix="/api/ocr")


def _object(body: Any) -> dict:
    if not isinstance(body, dict):
        raise DocumentError("ocr_bad_request", "the body must be a JSON object", status=422)
    return body


@router.get("/status")
def status() -> dict:
    """``{available, folder, missing, variable}``."""
    return ocr.status()


@router.post("/recognise")
def recognise(body: Any = Body(None)) -> dict:
    """``{}`` (or ``{pages: [n, ...]}``, step 35) -> pages recognised, pages left and ``info``."""
    body = _object(body)
    return ocr.recognise(body.get("pages"))


@router.post("/cancel")
def cancel(body: Any = Body(None)) -> dict:
    """``{}`` -> ``{stopped}``: ends the reading under way, whose answer is then ``ocr_cancelled``."""
    _object(body)
    return ocr.cancel()


@router.get("/progress")
def progress() -> dict:
    """``{running, done, total}``: the pages read so far by ``recognise``, without the document lock."""
    return ocr.progress()


@router.get("/opening")
def opening() -> dict:
    """``{propose, revision}``: does the document just opened hold no text at all (step 84)?"""
    return ocr.opening()


@router.post("/locate")
def locate(body: Any = Body(None)) -> dict:
    """``{page, point: [x, y]}`` -> the recognised word there."""
    body = _object(body)
    return ocr.locate(body.get("page"), body.get("point"))


@router.post("/scan-word")
def scan_word(body: Any = Body(None)) -> dict:
    """``{page, points}`` as for ``/api/textedit/locate`` -> ``{scan, words}``."""
    body = _object(body)
    return ocr.scan_word(body.get("page"), body.get("points"))


@router.post("/fix")
def fix(body: Any = Body(None)) -> dict:
    """``{page, point, text, revision}`` -> the result and ``info`` of the document."""
    body = _object(body)
    # A text of the editor (step 19) is retouched with the tool Texte only: the word and the
    # rectangle this correction erases (its plan, as ocr.fix makes it) must not touch one.
    def zones(doc, page_no):
        word = ocr._Word(doc[page_no], ocr._point(body.get("point")))
        text = " ".join(ocr._translated(textedit.check_text, body.get("text")).split())
        erase = ocr._Plan(word, text).erase * word.space.derotation
        erase.normalize()
        return [word.rect, erase]

    textlayer.refuse_editor_text(body.get("page"), body.get("revision"), zones)
    return ocr.fix(body.get("page"), body.get("point"), body.get("text"), body.get("revision"))

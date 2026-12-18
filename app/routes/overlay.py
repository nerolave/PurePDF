"""Routes of step 03 under /api/overlay/: fonts, free text, signature image, AcroForm fields.

Every body is read as plain JSON and checked by the engine, so an invalid input
gets a coded DocumentError (never a 500). Writes go through ``document.apply``
with a French label; the check runs first under the same lock, so a refused
input leaves the document and its history untouched.
"""

from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, Body, File, UploadFile

from app.engine import document, javascript, overlay
from app.engine.document import DocumentError

router = APIRouter(prefix="/api/overlay")


def _body(body: Any) -> dict:
    if not isinstance(body, dict):
        raise DocumentError("invalid_input", "the body must be a JSON object")
    try:
        # JSON may carry a lone surrogate (\ud800): no string of it can be
        # written, nor echoed in an error, so the whole body is refused here.
        json.dumps(body, ensure_ascii=False).encode("utf-8")
    except UnicodeEncodeError:
        raise DocumentError("invalid_input", "the body holds a string that is not valid Unicode") from None
    return body


@router.get("/fonts")
def fonts() -> dict:
    return {"fonts": [{k: v for k, v in f.items() if k != "file"} for f in overlay.list_fonts()]}


@router.post("/text")
def add_text(body: Any = Body(None)) -> dict:
    b = _body(body)
    with document.locked() as doc:
        args = overlay.check_text(doc, b.get("page"), b.get("x"), b.get("y"), b.get("text"),
                                  b.get("font"), b.get("size"), b.get("color"))
        document.apply("add_text", lambda d: overlay.insert_text(d, **args), label="Ajout de texte",
                       pages=document.own_pages(doc, [args["page"]]))
    return document.info()


@router.post("/image-file")
def image_file(file: UploadFile = File(...)) -> dict:
    data = file.file.read(overlay.MAX_IMAGE_BYTES + 1)
    return overlay.load_image(data)


@router.post("/image-path")
def image_path(body: Any = Body(None)) -> dict:
    return overlay.load_image_path(_body(body).get("path"))


@router.post("/image")
def add_image(body: Any = Body(None)) -> dict:
    b = _body(body)
    with document.locked() as doc:
        args = overlay.check_image(doc, b.get("page"), b.get("rect"), b.get("image"))
        document.apply("add_image", lambda d: overlay.insert_image(d, **args),
                       label="Ajout d'une signature", pages=document.own_pages(doc, [args["page"]]))
    overlay.release_image(args["image"])
    return document.info()


@router.get("/signature-fonts")
def signature_fonts() -> dict:
    """Step 08: the handwriting fonts of the list whose file is in the Windows font folder."""
    return {"fonts": [{k: v for k, v in f.items() if k != "file"} for f in overlay.handwriting_fonts()]}


@router.post("/signature-text")
def add_signature_text(body: Any = Body(None)) -> dict:
    b = _body(body)
    with document.locked() as doc:
        args = overlay.check_signature_text(doc, b.get("page"), b.get("x"), b.get("y"), b.get("text"),
                                            b.get("font"), b.get("size"), b.get("color"))
        document.apply("add_signature_text", lambda d: overlay.insert_text(d, **args),
                       label="Ajout d'une signature tapée", pages=document.own_pages(doc, [args["page"]]))
    return document.info()


@router.post("/signature-drawing")
def add_signature_drawing(body: Any = Body(None)) -> dict:
    b = _body(body)
    with document.locked() as doc:
        args = overlay.check_drawing(doc, b.get("page"), b.get("rect"), b.get("png"))
        document.apply("add_signature_drawing", lambda d: overlay.insert_drawing(d, **args),
                       label="Ajout d'une signature dessinée", pages=document.own_pages(doc, [args["page"]]))
    return document.info()


@router.get("/fields")
def fields() -> dict:
    with document.locked() as doc:
        # The token a field write must carry, read under the same lock as the fields.
        # `others`: signature fields and push buttons, shown on the page (step 08);
        # `javascript`: the file holds JavaScript the Editor does not apply itself; step 68 tells
        # it by a banner (app/static/javascript.js, GET /api/javascript), once per `open_id`.
        return {**overlay.list_fields(doc), "others": overlay.other_widgets(doc),
                "javascript": overlay.has_javascript(doc), "open_id": overlay.open_id(doc),
                "doc_token": overlay.doc_token(doc)}


@router.post("/field")
def set_field(body: Any = Body(None)) -> dict:
    b = _body(body)
    with document.locked() as doc:
        args = overlay.check_field(doc, b.get("page"), b.get("xref"), b.get("value"))
        overlay.check_token(doc, b.get("doc_token"))
        # step 68: the scripts of the field and the calculations (allowed JavaScript, or the usual
        # calculations the Editor does itself) may change fields of any page: all drawn again
        open_id = overlay.open_id(doc)
        pages = None if javascript.runs_on_change(doc, open_id) else document.field_pages(doc, args["xref"])

        def write(d) -> None:
            previous = javascript.field_value(d, args["xref"])
            overlay.set_field(d, **args)
            javascript.after_field(d, args["xref"], previous, open_id)

        document.apply("set_field", write, label="Remplissage d'un champ", pages=pages)
    return document.info()

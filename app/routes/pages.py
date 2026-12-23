"""Routes of step 02: page operations (/api/pages/...) and conversions (/api/convert/...).

Insert, merge and images to PDF take their files either by path (JSON, native
dialog of the window) or by bytes (multipart field ``files``, browser), with the
other values as JSON (body, or the multipart field ``options``).
"""

from __future__ import annotations

import os
from typing import Any

from fastapi import APIRouter, Depends, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel

from app.engine import convert, document, pages, partage
from app.engine.document import DocumentError
from app.routes.document import body_of, json_of

router = APIRouter()


class Rotate(BaseModel):
    pages: Any = None
    all: bool = False
    delta: Any = 90
    revision: Any = None  # optional, as in Pages and Move: refused when it is not the current one


class Pages(BaseModel):
    pages: Any = None
    revision: Any = None


class Move(BaseModel):
    pages: Any = None
    before: Any = None
    revision: Any = None


class Extract(BaseModel):
    pages: Any = None
    path: Any = None
    overwrite: bool = False
    confirm_unprotect: bool = False


class ToImages(BaseModel):
    pages: Any = None
    all: bool = False
    path: Any = None
    dpi: Any = convert.DEFAULT_DPI
    overwrite: bool = False
    confirm_unprotect: bool = False


class Range(BaseModel):
    text: Any = None
    revision: Any = None


class ToWord(BaseModel):
    pages: Any = None  # step 53: a list of page numbers (0 based); none means the whole document
    path: Any = None
    overwrite: bool = False
    confirm_unprotect: bool = False
    revision: Any = None  # step 65 (B17): required with ``pages``, the revision they were read on


async def _sources(request: Request) -> tuple[list[tuple[bytes, str]], dict]:
    """The files given (bytes and name, in order) and the other values of the request."""
    if request.headers.get("content-type", "").startswith("multipart/form-data"):
        form = await request.form()
        try:
            options = json_of(form.get("options") or "{}")
        except ValueError:
            raise DocumentError("bad_request", "options must be JSON") from None
        if not isinstance(options, dict):
            raise DocumentError("bad_request", "options must be a JSON object")
        files = []
        for item in form.getlist("files"):
            if isinstance(item, str):
                raise DocumentError("bad_request", "files must be files")
            files.append((await item.read(), item.filename or "fichier"))
        return files, options
    try:
        options = json_of(await request.body())
    except ValueError:
        raise DocumentError("bad_request", "the body must be JSON") from None
    if not isinstance(options, dict):
        raise DocumentError("bad_request", "the body must be a JSON object")
    paths = options.get("paths")
    if not isinstance(paths, list) or not all(isinstance(p, str) for p in paths):
        raise DocumentError("bad_request", "paths must be a list of file paths")
    files = [(await run_in_threadpool(pages.read_file, p), os.path.basename(p)) for p in paths]
    return files, options


def _passwords(options: dict) -> list | None:
    value = options.get("passwords")
    if value is None:
        return None
    if not isinstance(value, list) or not all(v is None or isinstance(v, str) for v in value):
        raise DocumentError("bad_request", "passwords must be a list")
    return value


@router.post("/api/pages/rotate")
def rotate(body: Rotate = Depends(body_of(Rotate))) -> dict:
    return pages.rotate(None if body.all else body.pages, body.delta, body.revision)


@router.post("/api/pages/delete")
def delete(body: Pages = Depends(body_of(Pages))) -> dict:
    return pages.delete(body.pages, body.revision)


@router.post("/api/pages/move")
def move(body: Move = Depends(body_of(Move))) -> dict:
    return pages.move(body.pages, body.before, body.revision)


@router.post("/api/pages/insert")
async def insert(request: Request) -> dict:
    files, options = await _sources(request)
    return await run_in_threadpool(pages.insert, files, _passwords(options), options.get("after"),
                                   options.get("revision"))


@router.post("/api/pages/merge")
async def merge(request: Request) -> dict:
    files, options = await _sources(request)
    return await run_in_threadpool(pages.merge, files, _passwords(options))


@router.post("/api/pages/extract")
def extract(body: Extract = Depends(body_of(Extract))) -> dict:
    return pages.extract(body.pages, body.path, overwrite=body.overwrite,
                         confirm_unprotect=body.confirm_unprotect)


@router.post("/api/convert/images-to-pdf")
async def images_to_pdf(request: Request) -> dict:
    # The state a discard is given on: the revision the page sends (the document it
    # showed when the human agreed), else the one the last refusal asked about, else
    # the one when the request came in, read before its files are received.
    asked = convert.asked_revision()
    if asked is None:
        asked = (await run_in_threadpool(document.info)).get("revision")
    files, options = await _sources(request)
    revision = options.get("revision")
    # an integer names the state agreed; null (no document on the page) or no value: the
    # state asked about; any other type is refused, never read as an absent value (02/B23)
    if revision is not None and type(revision) is not int:
        raise DocumentError("bad_request", "revision must be an integer", status=422)
    if revision is None:
        revision = asked
    return await run_in_threadpool(convert.images_to_pdf, files, options.get("discard") is True,
                                   revision)


@router.post("/api/convert/pdf-to-images")
def pdf_to_images(body: ToImages = Depends(body_of(ToImages))) -> dict:
    return convert.pdf_to_images(None if body.all else body.pages, body.path, dpi=body.dpi,
                                 overwrite=body.overwrite, confirm_unprotect=body.confirm_unprotect)


@router.post("/api/convert/pdf-to-word")
def pdf_to_word(body: ToWord = Depends(body_of(ToWord))) -> dict:
    # page numbers name the pages of one view only: a list comes with the revision of that view
    if body.pages is not None and body.revision is None:
        raise DocumentError("bad_request", "revision is required with pages", status=422)
    # followed and stopped as a share: /api/partage/avancement and /api/partage/annuler
    with partage.alone():
        return convert.pdf_to_word(body.path, overwrite=body.overwrite,
                                   confirm_unprotect=body.confirm_unprotect, pages=body.pages,
                                   revision=body.revision, step=partage.word_step)


@router.post("/api/pages/range")
def read_range(body: Range = Depends(body_of(Range))) -> dict:
    return pages.read_range(body.text, body.revision)

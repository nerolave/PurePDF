"""Route of step 54: POST /api/assembler makes one new document of several PDF files.

Body ``{"paths": [...], "revision": n}``: the files chosen by « Assembler avec PurePDF » of
the Explorer (see ``app/engine/assembler.py``); ``revision`` is the state of the current document
the page showed. A body of another shape is refused by a coded error that never quotes it.

Step 57: POST /api/assembler/verifier ``{"paths": [...]}`` reads the files as the assembly would,
and answers which ones it would take (``assembled``) and leave out (``skipped``), the current
document untouched: the host page of the window asks it before it opens a tab, so that nothing
assembled opens no tab (54/B02).
"""

from __future__ import annotations

import pymupdf
from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.engine import assembler, pages
from app.engine.document import DocumentError
from app.routes.document import body_of

router = APIRouter(prefix="/api")


class Assemble(BaseModel):
    paths: list[str]
    revision: int | None = None


def _restricted(path: str) -> bool:
    """A PDF that opens without a password but carries an encryption: an owner password and its
    restrictions (printing only, no copy), which the new document does not keep (54/B05)."""
    try:
        src = pymupdf.open(stream=pages.read_file(path), filetype="pdf")
    except Exception:  # noqa: BLE001  a file read again and gone or changed says nothing
        return False
    try:
        return not src.needs_pass and bool((src.metadata or {}).get("encryption"))
    finally:
        src.close()


@router.post("/assembler")
def assemble(body: Assemble = Depends(body_of(Assemble, "assemble_bad_request"))) -> dict:
    """Step 57: the answer names in ``restricted`` the files assembled whose restrictions are not
    carried over to the new document, as « Ouvrir » would say before dropping them."""
    result = assembler.assemble(body.paths, body.revision)
    taken = set(result["assembled"])
    restricted: list[str] = []
    for path in assembler.ordered(body.paths):
        name = assembler.name_of(path)
        if name in taken and name not in restricted and _restricted(path):
            restricted.append(name)
    return {**result, "restricted": restricted}


class Check(BaseModel):
    paths: list[str]


@router.post("/assembler/verifier")
def check(body: Check = Depends(body_of(Check, "assemble_bad_request"))) -> dict:
    assembled: list[str] = []
    skipped: list[dict] = []
    for index, path in enumerate(assembler.ordered(assembler.check_paths(body.paths))):
        name = assembler.name_of(path)
        data = None
        try:
            data = pages.read_file(path)
            pages._open_source(data, name, index, None).close()
        except DocumentError as error:
            skipped.append({"name": name, "reason": assembler._reason(error, data, path)})
            continue
        assembled.append(name)
    return {"assembled": assembled, "skipped": skipped}

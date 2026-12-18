"""Step 54: « Assembler avec PurePDF », several PDF files made one new document.

The files chosen in the Explorer come in any order (one process per file, step 54 of
``app/window.py``): they are put in the order of their names, natural and without the case of the
letters (``doc2`` before ``doc10``), then by their full path, the same file named twice kept once.
Each file is read and checked as « Fusionner » checks its sources (``pages._open_source``); a file
that cannot be read, that is not a PDF or that needs a password is left out and named in the answer
(``skipped``), and the others are assembled. No file chosen is ever written.

The new document replaces the current one as « Images vers PDF » does: refused
(``unsaved_changes``) when the current one has changes not saved; it has no file (« Sans
titre.pdf »), so « Enregistrer » asks where to write it, and it stays modified until saved, so a
closing asks before dropping it. Nothing is written to the disk.
"""

from __future__ import annotations

import ntpath
import os
import re

import pymupdf

from app.engine import document, pages, vierge
from app.engine.convert import _agreed_drop
from app.engine.document import DocumentError

NAME = vierge.NAME          # « Sans titre.pdf »: a new document, no file of its own
MAX_FILES = 100             # files of one assembly, at most
MAX_PATH = 32767            # the longest path of Windows

_DIGITS = re.compile(r"(\d+)")


def _natural(text: str) -> tuple:
    """Key of the natural order without case: « doc2 » before « doc10 », « B » after « a »."""
    return tuple((0, int(part), part) if part.isdigit() else (1, 0, part)
                 for part in _DIGITS.split(text.casefold()) if part != "")


def name_of(path: str) -> str:
    return ntpath.basename(path.replace("/", "\\")) or path


def ordered(paths: list[str]) -> list[str]:
    """``paths`` in the order of their names (natural, without case), then of their full paths;
    a path named twice (same file by its full path, case folded) is kept once."""
    seen: set[str] = set()
    unique = []
    for path in paths:
        key = os.path.normcase(os.path.abspath(path))
        if key not in seen:
            seen.add(key)
            unique.append(path)
    return sorted(unique, key=lambda p: (_natural(name_of(p)), _natural(p)))


def check_paths(paths) -> list[str]:
    if not isinstance(paths, list) or not paths:
        raise DocumentError("assemble_no_file", "no file to assemble", status=422)
    if len(paths) > MAX_FILES:
        raise DocumentError("assemble_too_many", f"more than {MAX_FILES} files", status=422)
    for path in paths:
        if not isinstance(path, str) or not path or len(path) > MAX_PATH or "\x00" in path:
            raise DocumentError("assemble_bad_path", "a path is not valid", status=422)
    return paths


def _reason(error: DocumentError, data: bytes | None, path: str) -> str:
    """What the page says of a file left out: ``protected``, ``not_pdf``, ``unreadable`` or
    ``missing``; a path that exists but is no file to read (a folder named ``x.pdf``) is
    ``unreadable``, only a path that does not exist is ``missing``."""
    if error.code in ("password_required", "wrong_password"):
        return "protected"
    if error.code == "file_not_found":
        return "unreadable" if os.path.lexists(path) else "missing"
    if error.code == "not_pdf" and data is not None and b"%PDF-" not in data[:1024]:
        return "not_pdf"
    return "unreadable"


def assemble(paths, revision: int | None = None) -> dict:
    """Open, as a new document never saved, the pages of ``paths`` one file after the other.

    ``revision``: the state of the current document the page showed; the current document must
    have no change not saved (no discard is ever given here). Answers ``info()`` with
    ``assembled`` (the names of the files, in their order) and ``skipped`` (``{name, reason}``)."""
    chosen = ordered(check_paths(paths))
    pdf = pymupdf.open()
    assembled: list[str] = []
    skipped: list[dict] = []
    try:
        for index, path in enumerate(chosen):
            name = name_of(path)
            data = None
            try:
                data = pages.read_file(path)
                src = pages._open_source(data, name, index, None)
            except DocumentError as error:
                skipped.append({"name": name, "reason": _reason(error, data, path)})
                continue
            try:
                pages._rename_doubles(pdf, src)  # « nom_2 », as « Insérer un PDF » (65/B33)
                pdf.insert_pdf(src)
            except Exception:  # noqa: BLE001  a file MuPDF cannot copy is left out, as unreadable
                skipped.append({"name": name, "reason": "unreadable"})
                continue
            finally:
                src.close()
            assembled.append(name)
        if not assembled:
            raise DocumentError("assemble_nothing", "no file could be assembled", status=422,
                                skipped=skipped)
        data = pdf.tobytes(garbage=3, deflate=True)
    finally:
        pdf.close()
    with document._lock:
        if revision is None:
            revision = document.info().get("revision")
        _agreed_drop(False, revision)
        document.open_bytes(data, name=NAME)
        # Never written to a file: modified until its first save, as « Images vers PDF »
        # (convert.images_to_pdf): a closing asks before dropping it.
        document._s.saved_id = -1
        document.apply("assemble", lambda doc: None, label="Assemblage de PDF")
    return {**document.info(), "assembled": assembled, "skipped": skipped}

"""Conversions of step 02: images to PDF, PDF to images, PDF to Word.

Files written apart follow ``pages.check_target`` and ``pages.write_atomic``: the
open document never changes and is never marked modified by a conversion.
"""

from __future__ import annotations

import contextlib
import io
import logging
import os
import tempfile
from typing import Iterable

import pymupdf

from app.engine import document, overlay
from app.engine.document import DocumentError
from app.engine.pages import _check_revision, check_pages, check_target, write_atomic

DPI_CHOICES = (72, 150, 300)
DEFAULT_DPI = 150


# ---- images to PDF -----------------------------------------------------------

def _image_page(data: bytes, name: str, index: int) -> bytes:
    """A one page PDF at the size of the image; MuPDF applies the EXIF orientation of a JPEG.

    The image must decode whole, by the check of the images of step 03 (03/B19): MuPDF pads
    a truncated image in silence and only says so in its warnings (02/B13).
    """
    where = {"source": index, "name": name}
    try:
        with overlay._decode_lock:
            pymupdf.TOOLS.mupdf_warnings(reset=True)
            pix = pymupdf.Pixmap(data)  # decodes only images: text, PDF or garbage fail here
            warnings = pymupdf.TOOLS.mupdf_warnings(reset=True)
            if warnings:
                raise ValueError(warnings.splitlines()[0])
            if overlay._sniff(data) == "jpeg":
                probed = pymupdf.Pixmap(overlay._probed_jpeg(data))
                pymupdf.TOOLS.mupdf_warnings(reset=True)
                if probed.digest != pix.digest:
                    raise ValueError("a scan of the JPEG stops before its end")
        img = pymupdf.open(stream=data)
    except Exception as exc:
        raise DocumentError("not_image", f"not a readable image: {name}: {exc}", **where) from None
    try:
        # The decode by Pixmap above already refused every kind that is not a raster image;
        # MuPDF names BMP and TIFF by their own "format" (not "Image"), still images.
        if img.is_pdf or img.page_count != 1:
            raise DocumentError("not_image", f"not a readable image: {name}", **where)
        return img.convert_to_pdf()
    except DocumentError:
        raise
    except Exception as exc:
        raise DocumentError("not_image", f"not a readable image: {name}: {exc}", **where) from None
    finally:
        img.close()


# Revision of the document the last refusal asked about: the state a discard sent
# without its own revision answers (the page asks the human on that refusal).
_asked: int | None = None


def asked_revision() -> int | None:
    """The state the last ``unsaved_changes`` refusal of a conversion was about."""
    return _asked


def _agreed_drop(discard: bool, revision: int | None) -> None:
    """Refuse (409) to drop unsaved changes nobody agreed to drop.

    A discard holds only for the document and the state it was given on, named by
    ``revision`` of ``info()`` (it changes on every open, operation and undo): a
    document opened or changed since was never agreed to be dropped, and the error
    says so (``changed``) for the page to ask again. Called under the lock.
    """
    global _asked
    if not document.is_modified():
        return
    current = document.info().get("revision")
    if discard and current == revision:
        return
    _asked = current
    if not discard:
        raise DocumentError("unsaved_changes", "the current document has unsaved changes",
                            status=409)
    raise DocumentError("unsaved_changes", "the current document has unsaved changes",
                        status=409, changed=True)


def images_to_pdf(images: list[tuple[bytes, str]], discard: bool = False,
                  revision: int | None = None) -> dict:
    """Open, as a new document marked modified until saved, one page per image in order.

    ``revision``: the state of the current document the discard was given on (the
    one the page showed, or the one when the request came in); ``None``: now.
    """
    if not images:
        raise DocumentError("no_source", "no image given")
    if revision is None:
        revision = document.info().get("revision")
    # Every image is decoded before the question of dropping the changes: a file that is
    # not a readable image is refused without it (02/B21).
    pdf = pymupdf.open()
    try:
        for i, (data, name) in enumerate(images):
            part = pymupdf.open(stream=_image_page(data, name, i), filetype="pdf")
            pdf.insert_pdf(part)
            part.close()
        data = pdf.tobytes(garbage=3, deflate=True)
    finally:
        pdf.close()
    stem = os.path.splitext(os.path.basename(images[0][1] or ""))[0] or "images"
    # The re-entrant lock of the document is held from opening to marking, so no
    # other request sees the new document before it counts as never saved.
    with document._lock:
        # The conversion took seconds outside the lock: checked on the state it ends
        # on, a document opened or changed meanwhile is asked about again.
        _agreed_drop(discard, revision)
        document.open_bytes(data, name=stem + ".pdf", discard=discard)
        # Never written to a file: it stays modified whatever the undo history, so
        # "Ouvrir" or closing asks before dropping it, until its first save (which
        # sets saved_id to the current state_id; the ordinary rule applies after).
        # No state_id is ever negative. Contract need of the core: an
        # ``open_bytes(..., unsaved=True)``, which would replace this private write.
        document._s.saved_id = -1
        # Kept for the undo history the page shows ("Annuler Images vers PDF"):
        # the step changes nothing, so undoing it keeps every page.
        document.apply("images_to_pdf", lambda doc: None, label="Images vers PDF")
    return document.info()


# ---- PDF to images -------------------------------------------------------------

def image_targets(path: str, pages: list[int], overwrite: bool) -> list[str]:
    """``<base>_p<number>.png`` per page, every name checked before the first is written."""
    target = check_target(path, ".png", overwrite=True)
    base = target[: -len(".png")]
    names = [f"{base}_p{n + 1:03d}.png" for n in pages]
    for name in names:
        check_target(name, ".png", overwrite)
    return names


def pdf_to_images(pages: Iterable | None, path: str, dpi: int = DEFAULT_DPI,
                  overwrite: bool = False, confirm_unprotect: bool = False) -> dict:
    """Write each page (``None``: every page) as a PNG at ``dpi``, rotation included.

    The pages are written one at a time, each through its own temporary file put in place
    at once: a process stopped meanwhile leaves at most one temporary file (02/B17). A
    failure puts back every file replaced so far (B10 of step 02): the former content of
    each target is read before it is replaced, and a read-only target is refused before
    the first write, as the extract and PDF to Word refuse it (02/B16).
    """
    if type(dpi) is not int or dpi not in DPI_CHOICES:
        raise DocumentError("bad_dpi", f"resolution must be one of {DPI_CHOICES}: {dpi!r}")
    with document.locked() as doc:
        selected = check_pages(pages, doc.page_count)
    names = image_targets(path, selected, overwrite)
    with document.locked() as doc:
        _ask_unprotect(doc, confirm_unprotect)
    for name in names:
        if os.path.exists(name) and not os.access(name, os.W_OK):
            raise DocumentError("write_failed", f"write failed: {name} is read-only", status=500)
    folder = os.path.dirname(names[0])
    former: dict[str, bytes] = {}
    done: list[str] = []
    tmp = None
    try:
        for n, name in zip(selected, names):
            with document.locked() as doc:
                png = doc[n].get_pixmap(dpi=dpi, alpha=False).tobytes("png")
            if os.path.exists(name):
                with open(name, "rb") as fh:
                    former[name] = fh.read()
            fd, tmp = tempfile.mkstemp(prefix=".~", suffix=".tmp", dir=folder)
            with os.fdopen(fd, "wb") as fh:
                fh.write(png)
            document.replace_flushed(tmp, name)
            tmp = None
            done.append(name)
    except BaseException as exc:
        if tmp is not None:
            with contextlib.suppress(OSError):
                os.remove(tmp)
        _put_back(done, former, folder, exc)
        if isinstance(exc, DocumentError) or not isinstance(exc, Exception):
            raise
        raise DocumentError("write_failed", f"write failed: {type(exc).__name__}: {exc}",
                            status=500) from exc
    return {"files": names, "folder": folder, "count": len(names)}


def _put_back(done: list[str], former: dict[str, bytes], folder: str, exc: BaseException) -> None:
    """Undo the files ``done``: a new one removed, a replaced one given back its content.

    Should that fail (rare), the error names the files left replaced and the copies of
    their former content, kept in ``.~old-*.tmp`` files of the folder.
    """
    replaced, kept = [], []
    for name in reversed(done):
        backup = None
        try:
            if name not in former:
                os.remove(name)
                continue
            fd, backup = tempfile.mkstemp(prefix=".~old-", suffix=".tmp", dir=folder)
            with os.fdopen(fd, "wb") as fh:
                fh.write(former[name])
            os.replace(backup, name)
        except OSError:
            replaced.append(name)
            if backup is not None and os.path.exists(backup):
                kept.append(backup)
    if replaced:
        raise DocumentError("partial_write",
                            f"write failed after replacing {replaced}: {type(exc).__name__}: {exc}",
                            status=500, replaced=sorted(replaced), kept=kept) from exc


def _ask_unprotect(doc: pymupdf.Document, confirm_unprotect: bool) -> None:
    """Refuse (409) to write the content of a PDF whose copy is forbidden without the answer.

    PDF to Word and PDF to images write it without any restriction: asked first, as the
    extract asks, whenever the permissions forbid the copy and the owner password is not
    known (02/B18). Called under the lock.
    """
    state = document._s
    enc = state.encryption
    owner_known = bool(enc) and (enc.get("declared") or enc.get("owner_pw") == enc.get("user_pw"))
    if confirm_unprotect or owner_known or not (state.unknown_owner or enc):
        return
    if not doc.permissions & pymupdf.PDF_PERM_COPY:
        raise DocumentError("would_remove_protection",
                            "the file written would not keep the restrictions of this PDF",
                            status=409)


# ---- PDF to Word -----------------------------------------------------------------

class _QuietPdf2docx(logging.Filter):
    """pdf2docx logs to the root logger; its page errors are kept, shown as WARNING."""

    def filter(self, record: logging.LogRecord) -> bool:
        if record.levelno >= logging.ERROR and "pdf2docx" in (record.pathname or ""):
            record.levelno, record.levelname = logging.WARNING, "WARNING"
        return True


def _converter():
    root = logging.getLogger()
    handlers, level = list(root.handlers), root.level
    from pdf2docx import Converter  # its import calls logging.basicConfig at INFO

    for handler in root.handlers[:]:
        if handler not in handlers:
            root.removeHandler(handler)
    root.setLevel(level)
    if not any(isinstance(f, _QuietPdf2docx) for f in root.filters):
        root.addFilter(_QuietPdf2docx())
    return Converter


def pdf_to_word(path: str, overwrite: bool = False, confirm_unprotect: bool = False,
                pages: Iterable | None = None, revision=None) -> dict:
    """Write a .docx of the current state of the document (unsaved changes included).

    ``pages`` (step 53, optional): the page numbers (0 based) to convert, written in the
    order of the document; none means every page. Kept on the working copy only.
    ``revision`` (step 65, B17, optional here, required by the route with ``pages``): the one
    the pages were read on; another one is refused (``stale_revision``)."""
    target = check_target(path, ".docx", overwrite)
    with document.locked() as doc:
        _check_revision(revision)
        selected = None if pages is None else check_pages(pages, doc.page_count)
        _ask_unprotect(doc, confirm_unprotect)
        # Decrypt a copy, never the open document: ``doc.tobytes()`` would strip its
        # encryption in memory and every later save would be refused (B36, B38 of step 20).
        work = document.copy_of(doc)
    try:
        if selected is not None and selected != list(range(work.page_count)):
            work.select(selected)
        data = work.tobytes()
    finally:
        work.close()
    Converter = _converter()
    # The PDF (decrypted by tobytes) and the .docx stay in memory while converting:
    # a process stopped meanwhile (window closed) leaves no clear copy on the disk.
    # Only the finished .docx is written, through write_atomic.
    docx = io.BytesIO()
    try:
        converter = Converter(stream=data)
        try:
            converter.convert(docx)
        finally:
            converter.close()
    except Exception as exc:
        raise DocumentError("write_failed", f"write failed: {type(exc).__name__}: {exc}",
                            status=500) from exc
    content = docx.getvalue()

    def write(tmp: str) -> None:
        with open(tmp, "wb") as fh:
            fh.write(content)

    write_atomic(target, write)
    return {"path": target}

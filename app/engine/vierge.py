"""Step 22: a new document of one blank A4 portrait page, never written to the disk.

It replaces the current document as an opening does: refused (``unsaved_changes``) when the
current one has changes not saved and no discard was agreed for its state (the guard of
``convert._agreed_drop``, shared with « Images vers PDF »). Unlike « Images vers PDF », the
blank document is not marked modified: its first change makes it so, and undoing that change
brings it back to unmodified (the ordinary rule ``state_id != saved_id``). Without a path,
« Enregistrer » gets ``needs_path`` and the page goes to « Enregistrer sous ».
"""

from __future__ import annotations

import pymupdf

from app.engine import document
from app.engine.convert import _agreed_drop

NAME = "Sans titre.pdf"
WIDTH, HEIGHT = 595, 842  # A4 portrait, in points


def _blank_pdf() -> bytes:
    pdf = pymupdf.open()
    try:
        pdf.new_page(width=WIDTH, height=HEIGHT)
        return pdf.tobytes()
    finally:
        pdf.close()


def new_blank(discard: bool = False, revision: int | None = None) -> dict:
    """Open the blank document in place of the current one; ``revision`` as in ``images_to_pdf``."""
    data = _blank_pdf()
    with document._lock:
        if revision is None:
            revision = document.info().get("revision")
        _agreed_drop(discard, revision)
        return document.open_bytes(data, name=NAME, discard=discard)


def close_document(discard: bool = False, revision: int | None = None) -> dict:
    """« Fermer le document » (2026-11-24): no document open afterwards, as at launch.

    Refused like the blank page (``unsaved_changes``) when the current document has changes
    not saved and no discard was agreed for its state; nothing open is not an error."""
    with document._lock:
        if revision is None:
            revision = document.info().get("revision")
        _agreed_drop(discard, revision)
        document.close()
        return document.info()

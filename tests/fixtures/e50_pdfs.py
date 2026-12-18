"""PDF files of the step 50 tests, built by PyMuPDF only (never ReportLab: a form of
ReportLab carries NeedAppearances, which slows the load of every page).

* ``required_form()``: the two pages of ``e03_pdfs.form_pdf`` with the flag « required » on
  ``nom`` (text), ``accord`` (check box), ``reponse`` (radio group, no button chosen),
  ``fixe`` (read only, so it never counts) and ``remarque`` (text of page 2). ``ville`` and
  ``couleur`` stay optional. Empty required fields that count: ``REQUIRED_EMPTY``.
* ``flat_pages(pages, blank)``: ``pages`` pages of the flat form of step 30 (9 proposals
  a page), the pages of ``blank`` left blank (no proposal).
"""

from __future__ import annotations

import pymupdf

from fixtures import e03_pdfs, e30_pdfs

REQUIRED = ("nom", "accord", "reponse", "fixe", "remarque")
# in the order of the pages, then of tabulation
REQUIRED_EMPTY = ("nom", "accord", "reponse", "remarque")
PROPOSALS_PER_PAGE = len(e30_pdfs.EXPECTED)


def _field_xref(doc: pymupdf.Document, xref: int) -> int:
    """The object that carries the name of the field of widget ``xref`` (its parent for a kid)."""
    if doc.xref_get_key(xref, "T")[0] == "null":
        kind, parent = doc.xref_get_key(xref, "Parent")
        if kind == "xref":
            return int(parent.split()[0])
    return xref


def set_required(doc: pymupdf.Document, names) -> None:
    """Set the flag « required » (bit 2 of /Ff) on the fields named ``names``."""
    for page in doc:
        for widget in page.widgets():
            if widget.field_name not in names:
                continue
            target = _field_xref(doc, widget.xref)
            kind, value = doc.xref_get_key(target, "Ff")
            flags = int(value) if kind == "int" else 0
            doc.xref_set_key(target, "Ff", str(flags | 2))


def required_form() -> bytes:
    doc = pymupdf.open("pdf", e03_pdfs.form_pdf())
    set_required(doc, REQUIRED)
    data = doc.tobytes(garbage=1, deflate=True)
    doc.close()
    return data


def flat_pages(pages: int = 27, blank: tuple = (5, 17)) -> bytes:
    doc = pymupdf.open()
    for i in range(pages):
        page = doc.new_page(width=e30_pdfs.A4[0], height=e30_pdfs.A4[1])
        if i not in blank:
            e30_pdfs._draw_flat_form(page)
    return e30_pdfs._save(doc)

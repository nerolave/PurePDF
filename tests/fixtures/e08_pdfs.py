"""PDF files and helpers of the step 08 tests, built here (no real file leaves the machine)."""

from __future__ import annotations

import re
from pathlib import Path

import pymupdf

LETTERS = "ABCDEFGHIJ"


def named_pages_pdf(count: int = 5) -> bytes:
    """``count`` A4 pages, each one named by its text: "Page A", "Page B"..."""
    doc = pymupdf.open()
    for letter in LETTERS[:count]:
        page = doc.new_page(width=595, height=842)
        page.insert_text((72, 120), f"Page {letter}", fontsize=36)
    data = doc.tobytes()
    doc.close()
    return data


LONE_WORD_LINES = (
    "Ce paragraphe de trois lignes porte un mot",
    "remarquable au milieu de sa seconde ligne, et",
    "rien ne gêne sa place sous lui sur la page.",
)


def lone_word_pdf() -> bytes:
    """One paragraph of three lines (Helvetica 11 pt, step 13.2), an empty page below it:
    room for a word set much larger (B05 of step 08)."""
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    for i, line in enumerate(LONE_WORD_LINES):
        page.insert_text((72, 120 + 13.2 * i), line, fontsize=11, fontname="helv")
    data = doc.tobytes()
    doc.close()
    return data


def names_of(path) -> list[str]:
    """Letters of the pages of a PDF file, in its order, read from the text of each page."""
    doc = pymupdf.open(path)
    try:
        out = []
        for page in doc:
            found = re.search(r"Page ([A-J])\b", page.get_text())
            out.append(found.group(1) if found else "?")
        return out
    finally:
        doc.close()


def order_by_api(page, folder: Path) -> list[str]:
    """Order of the pages of the open document, read on the pages themselves.

    The whole document is written apart by the extract route of step 02 (no dialog,
    the document is unchanged), then the text of each written page is read.
    """
    count = page.evaluate("Editor.api('/api/document').then(d => d.page_count)")
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"order_{len(list(folder.glob('order_*.pdf')))}.pdf"
    page.evaluate("""([pages, path]) => Editor.api('/api/pages/extract',
                       {json: {pages, path, overwrite: true}, quiet: true})""",
                  [list(range(count)), str(target)])
    return names_of(target)


def revision(page) -> int:
    return page.evaluate("Editor.api('/api/document').then(d => d.revision)")

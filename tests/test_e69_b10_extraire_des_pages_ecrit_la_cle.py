"""Step 69, B10 (review): once the JavaScript of a file is allowed, an extract of its pages
(``document.copy_of``, then ``part.save`` without the hooks of ``before_save``) must keep the /JS
of an action not of type JavaScript as it is in the original, never a private key in its place."""
from __future__ import annotations

import pymupdf

from app.engine import document
from app.engine import javascript as js
from test_e69_javascript_moteur import STRAY, _two


def _texts(doc: pymupdf.Document) -> str:
    return " ".join(doc.xref_object(x, compressed=True) for x in range(1, doc.xref_length()))


def test_an_extract_after_the_javascript_allowed_keeps_the_script_of_the_original():
    doc = _two("C", STRAY)
    js.choose("opening-b10", True, doc)
    js.activate(doc)
    part = document.copy_of(doc)
    try:
        saved = pymupdf.open("pdf", part.tobytes(garbage=3, deflate=True))
    finally:
        part.close()
    text = _texts(saved)
    assert "/JS" in text and "EditeurPdfJS" not in text, text[:400]

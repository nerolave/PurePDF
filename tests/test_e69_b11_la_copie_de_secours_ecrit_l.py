"""Step 69, B11 (review): the backup copy (``document._snapshot``, read back by another process
after a crash) of a file whose JavaScript is allowed must keep the /JS of an action not of type
JavaScript, never a private key whose name changes with every process."""
from __future__ import annotations

import pymupdf

from app.engine import document
from app.engine import javascript as js
from test_e69_javascript_moteur import STRAY, _two


def test_the_backup_after_the_javascript_allowed_keeps_the_script_and_its_analysis():
    doc = _two("F", STRAY)
    js.choose("opening-b11", True, doc)
    js.activate(doc)
    back = pymupdf.open("pdf", document._snapshot(doc))
    text = " ".join(back.xref_object(x, compressed=True) for x in range(1, back.xref_length()))
    assert "/JS" in text and "EditeurPdfJS" not in text, text[:400]
    assert any(s.get("trigger") and s["class"] == js.SUSPECT for s in js.analyse(back))

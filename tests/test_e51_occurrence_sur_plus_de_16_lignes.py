"""Step 51, security pass t2: an occurrence over more than 16 lines is marked only on its 16 first.

Defect: « Chercher et masquer » with a free expression whose occurrence runs over more than
16 lines (one word per line, as in a narrow column) gives back the rectangles of its 16 first
lines only (``MAX_ZONES``), without a word; « Marquer la sélection » then « Appliquer » leave
the rest of the occurrence in the saved file. Expected (recipe points 4 and 6): each checked
occurrence is marked whole, or the list says it cannot be; nothing found and marked is left.
"""

from __future__ import annotations

import pymupdf

from app.engine import document, structure

WORDS = [f"ligne{i:02d}" for i in range(20)]


def _column() -> bytes:
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    page.insert_text((72, 40), "Bonjour", fontsize=11)
    for i, w in enumerate(WORDS):
        page.insert_text((72, 70 + 18 * i), w, fontsize=11, fontname="helv")
    return doc.tobytes(garbage=3, deflate=True)


def _streams(doc: pymupdf.Document) -> bytes:
    """Every decompressed stream and every object source of ``doc``, lowered (hex strings
    of a content stream are matched by ``_holds``)."""
    out = b""
    for xref in range(1, doc.xref_length()):
        if doc.xref_is_stream(xref):
            out += doc.xref_stream(xref) or b""
        out += (doc.xref_object(xref) or "").encode("latin-1", "replace")
    return out.lower()


def _holds(raw: bytes, word: str) -> bool:
    """``word`` written in ``raw`` (lowered), as a literal string or as a hex string."""
    return word.lower().encode() in raw or word.encode().hex().encode() in raw


def test_an_occurrence_of_twenty_lines_is_marked_and_erased_whole(tmp_path):
    document.open_bytes(_column(), name="colonne.pdf", discard=True)
    with document.locked() as doc:  # precondition: every word on the page, one per line
        assert all(w in doc[0].get_text().split() for w in WORDS)
        assert all(_holds(_streams(doc), w) for w in WORDS)  # and written in the file
    found = structure.find([], " ".join(WORDS))
    assert len(found["occurrences"]) == 1, found["occurrences"]
    occurrence = found["occurrences"][0]
    assert occurrence["excerpt"]["match"] == " ".join(WORDS)  # the list shows the whole expression
    structure.add_marks([{"page": 0, "rects": occurrence["rects"]}], found["revision"], "selection")
    structure.apply_redactions(None, document.info()["revision"])
    path = tmp_path / "out.pdf"
    document.save(str(path))
    left = [w for w in WORDS if w in pymupdf.open(path)[0].get_text()]
    assert left == [], f"words of the occurrence found, marked and applied still in the file: {left}"
    raw = _streams(pymupdf.open(path))
    left = [w for w in WORDS if _holds(raw, w)]
    assert left == [], f"words of the occurrence still in a stream or an object of the file: {left}"
    assert _holds(raw, "Bonjour")  # the text out of the occurrence stays

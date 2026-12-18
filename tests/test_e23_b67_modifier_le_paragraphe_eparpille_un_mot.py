"""Step 23, security pass of round 3: "Modifier le paragraphe" scatters a paragraph written in
a simple embedded font that has no ``/Widths``.

Defect: ``fonts._simple_widths`` (B60, round 3) gives every code the ``/MissingWidth`` of the
descriptor, 0 when it is absent, as soon as the font has no ``/Widths``. MuPDF then draws
the glyphs with the advances of the embedded font file, so the plan of the paragraph editor
measures every word 0 wide while the page draws it at its true width: ``richtext.edit``
reports no error, but the rewritten paragraph is read one word per line (``Objet``,
``: relevé``, ``des``, ``contrats``...), each line shifted, instead of the two or three lines
of the text. Before round 3 (11714b5) the font was replaced by Arial and the paragraph kept
its lines.

Expected: the paragraph is rewritten on a few lines (true widths of the font file, or the
replacement font), never one word per line.
"""

from __future__ import annotations

import pymupdf

from app.engine import document, richtext
from fixtures import e23_t3a_pdfs


class Precondition(Exception):
    """The forged PDF is not what the test needs: no defect is claimed."""


def _forged() -> bytes:
    doc = pymupdf.open("pdf", e23_t3a_pdfs.simple_subset_pdf())
    font = doc[0].get_fonts(full=True)[0][0]
    doc.xref_set_key(font, "Widths", "null")
    return doc.tobytes()


def _lines(doc) -> list:
    return [" ".join(s["text"] for s in ln["spans"]) for b in doc[0].get_text("dict")["blocks"]
            for ln in b.get("lines", [])]


def test_paragraph_editor_on_a_simple_font_without_widths():
    data = _forged()
    # precondition, read apart: no /Widths, and MuPDF reads the two lines whole, one line each
    with pymupdf.open("pdf", data) as doc:
        font = doc[0].get_fonts(full=True)[0][0]
        kind = doc.xref_get_key(font, "Widths")[0]
        before = _lines(doc)
    if kind != "null" or [ln.strip() for ln in before] != e23_t3a_pdfs.LINES:
        raise Precondition(f"forged PDF: Widths {kind}, lines {before!r}")
    document.open_bytes(data, name="sans-widths.pdf", discard=True)
    a = richtext.analyze(0)
    block = next(b for b in a["blocks"] if "Objet" in b["text"])
    passages = [{k: s[k] for k in ("text", "size", "bold", "italic", "color")} | {"font": s["font_id"]}
                for s in block["spans"]]
    passages[-1]["text"] = passages[-1]["text"].replace("comptes", "contrats et des relevés de la banque de Lyon")
    richtext.edit(0, [ln["rect"] for ln in block["lines"]], passages, revision=a["revision"],
                  align=block["align"], line_height=block.get("line_height"))
    with document.locked() as doc:
        after = _lines(doc)
    # the first line plus the paragraph (about 180 pt of text per line): at most six lines
    assert len(after) <= 6, f"{len(after)} lines read back: {after!r}"

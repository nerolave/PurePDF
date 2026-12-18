"""B60 of step 23, recipe point 21 (added by the human): "Corriger le texte" rewrote in
Arial a text written in a simple TrueType subset font, even when every letter of the
new text exists in that font.

Defect: a PDF of ReportLab writes its text in ``AAAAAA+DejaVuSans``, a simple TrueType
font (not Type 0), no ``/Encoding``, ``/FirstChar 0``, one byte codes of its own and a
``ToUnicode`` table of about 100 letters. ``fonts.choose`` only reused a font object of
the page when it was a Type 0 ``Identity-H`` font; the font extracted for
``_buffer_plan`` has a cmap from those codes, not from Unicode, so ``has_glyph`` failed
and the engine took Arial (``substituted``), even for the original text typed again.

Expected (point 21): the text is written again in the font of the PDF (one byte codes,
widths of ``/Widths`` from ``/FirstChar``, checked by ``_draws``), not substituted; a
letter missing from the subset ("ù") still goes to the replacement font. The paragraph
editor ("Modifier le paragraphe") goes through the same path and keeps the font too.
The PDF is built by the test (``fixtures/e23_t3a_pdfs.py``), nothing comes from a file
of the user.
"""

from __future__ import annotations

import pymupdf
import pytest

from app.engine import document, richtext, textedit
from fixtures import e23_t3a_pdfs

NAME = e23_t3a_pdfs.BASEFONT[7:]  # the name the page shows, without the subset prefix


def _open() -> None:
    data = e23_t3a_pdfs.simple_subset_pdf()
    # precondition, read apart: a simple TrueType subset whose codes are not Unicode
    with pymupdf.open("pdf", data) as doc:
        entry = doc[0].get_fonts(full=True)[0]
        buffer = doc.extract_font(entry[0])[3]
        text = doc[0].get_text()
    if (entry[2] != "TrueType" or entry[3] != e23_t3a_pdfs.BASEFONT or entry[5] != ""
            or pymupdf.Font(fontbuffer=buffer).has_glyph(ord("o"))
            or e23_t3a_pdfs.LINES[0] not in text):
        raise RuntimeError(f"forged PDF: {entry}, {text!r}")
    document.open_bytes(data, name="b60.pdf")


def _point(word: str) -> list:
    with document.locked() as doc:
        r = pymupdf.Rect([w for w in doc[0].get_text("words") if w[4] == word][0][:4])
    return [(r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2]


def _fonts_of(text: str) -> set:
    """Fonts of the spans that hold a letter of ``text`` on its line."""
    with document.locked() as doc:
        hit = doc[0].search_for(text)
        assert hit, (text, doc[0].get_text())
        return {s["font"] for b in doc[0].get_text("dict")["blocks"] for ln in b.get("lines", [])
                for s in ln["spans"] if s["text"].strip() and pymupdf.Rect(s["bbox"]).intersects(hit[0])}


@pytest.mark.parametrize("new, kept", [
    ("26 octobre 2026.", True),  # the original text typed again
    ("27 novembre 2026.", True),  # other letters, all in the subset
    ("Où le 26.", False),  # "ù" is not in the subset
])
def test_correct_text_keeps_a_simple_truetype_subset_font(new, kept):
    _open()
    out = textedit.replace(0, [_point("26"), _point("2026.")], new, document.info()["revision"])
    assert out["substituted"] is (not kept), out
    fonts = _fonts_of(new)
    if kept:
        assert out["font"] == NAME and fonts == {NAME}, (out, fonts)
    else:
        assert out["font"].startswith("Arial") and fonts and NAME not in fonts, (out, fonts)


def test_paragraph_editor_keeps_a_simple_truetype_subset_font():
    _open()
    a = richtext.analyze(0)
    b = next(x for x in a["blocks"] if "Objet" in x["text"])
    passages = [{k: s[k] for k in ("text", "size", "bold", "italic", "color")} | {"font": s["font_id"]}
                for s in b["spans"]]
    passages[-1]["text"] = passages[-1]["text"].replace("comptes", "contrats")
    out = richtext.edit(0, [ln["rect"] for ln in b["lines"]], passages, revision=a["revision"],
                        align=b["align"], line_height=b.get("line_height"))
    assert out["substitutions"] == [], out
    assert _fonts_of("contrats") == {NAME}

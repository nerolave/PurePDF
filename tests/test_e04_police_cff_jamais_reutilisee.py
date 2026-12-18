"""Defect (security pass, tour 3 of step 04): an embedded CFF font is never reused, even when whole.

Since tour 3, ``fonts._drawn`` answers False for any font whose outlines it cannot
read (CFF, Type 1), and ``_buffer_plan`` now asks it too: a document whose text is
in an embedded CFF font (OpenType CFF, Type 1C, the fonts of most PDF made by
Adobe programs or LaTeX) always gets the replacement font and its warning, even
for a new text whose every letter the original font has and draws. The ink check
of ``run()`` already proves that each letter leaves ink.

Expected (recipe 8): when the original font has every letter of the new text
(whole font, or subset that holds them), the new text is written in that font, the
span read back carries its name, and no replacement is said.
"""

from __future__ import annotations

import pymupdf

from app.engine import document, textedit

LINE = "Objet Facture du mois"
NEW = "Facteur"  # every letter is in LINE


def cff_pdf() -> bytes:
    """The text in Nimbus Roman (a CFF font shipped with PyMuPDF), embedded whole."""
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    page.insert_font(fontname="F0", fontbuffer=pymupdf.Font("tiro").buffer)
    page.insert_text((72, 100), LINE, fontsize=12, fontname="F0")
    return doc.tobytes(garbage=3, deflate=True)


def test_a_whole_cff_font_that_has_every_letter_is_reused():
    data = cff_pdf()
    # Precondition, read apart: one embedded CFF font, whole (no subset prefix), that has
    # every letter of NEW and draws each one.
    src = pymupdf.open("pdf", data)
    fonts_of_page = src[0].get_fonts(full=True)
    assert len(fonts_of_page) == 1, fonts_of_page
    xref, ext, _type, basefont = fonts_of_page[0][:4]
    assert ext == "cid" and "+" not in basefont, fonts_of_page
    buffer = src.extract_font(xref)[3]
    assert buffer[:4] == b"\x01\x00\x04\x02"  # CFF header
    font = pymupdf.Font(fontbuffer=buffer)
    assert all(font.has_glyph(ord(c)) for c in NEW)
    probe = pymupdf.open()
    pp = probe.new_page(width=200, height=60)
    pp.insert_font(fontname="T0", fontbuffer=buffer)
    for c in set(NEW):
        pp.insert_text((10, 40), c, fontsize=24, fontname="T0")
    assert any(b < 128 for b in pp.get_pixmap(alpha=False, colorspace=pymupdf.csGRAY).samples)

    document.open_bytes(data, name="cff.pdf")
    with document.locked() as doc:
        r = pymupdf.Rect([w for w in doc[0].get_text("words") if w[4] == "Facture"][0][:4])
    result = textedit.replace(0, [[(r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2]], NEW,
                              document.info()["revision"])
    with document.locked() as doc:
        hit = doc[0].search_for(NEW)
        spans = [s["font"] for b in doc[0].get_text("dict")["blocks"] for line in b.get("lines", [])
                 for s in line["spans"] if NEW in s["text"]]
    assert hit and spans, spans
    assert not result["substituted"] and all("Nimbus" in f for f in spans), (
        f"the original font {result['original_font']!r} has every letter of {NEW!r}, "
        f"yet the text is written in {result['font']!r} (substituted={result['substituted']}), "
        f"spans read back: {spans}")

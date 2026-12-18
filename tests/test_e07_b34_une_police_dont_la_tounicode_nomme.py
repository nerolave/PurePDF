"""Recipe points 12 and 14, the PDF opened as an outside input: what is written between two
words leaves no ink.

Defect: since a word followed by another ends with a real space glyph (B31), the engine
writes, in the original font, the code that the font's ToUnicode names U+0020. When a
malformed ToUnicode names a visible glyph so (here the bullet of Arial, the words of the PDF
being placed one by one, with no space glyph), every gap of the rewritten paragraph shows
a bullet: "Paragraphe•dont•la•police". The text reads back right, so no check sees it, and
no warning is shown. Before the round the same edit drew no bullet.

Expected: no ink inside the box of any character that reads as a space in the rewritten
block (the space is written by an invisible glyph, by a gap, or by a replacement font).
"""

from __future__ import annotations

import numpy as np
import pymupdf

from app.engine import document, richtext
from test_e07_richtext import rects

ARIAL = "C:/Windows/Fonts/arial.ttf"
LINES = ["Paragraphe dont la police nomme une puce", "comme une espace dans sa table de lecture,",
         "chaque mot posé seul par le logiciel."]
ZOOM = 3.0


def _pdf() -> bytes:
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    page.insert_font(fontname="FA", fontfile=ARIAL)
    font = pymupdf.Font(fontfile=ARIAL)
    y = 120
    for line in LINES:
        x = 72
        for word in line.split(" "):
            page.insert_text((x, y), word, fontsize=12, fontname="FA")
            x += font.text_length(word + " ", fontsize=12)
        y += 18
    data = doc.tobytes(garbage=3, deflate=True)
    doc.close()
    doc = pymupdf.open("pdf", data)
    xref = next(e[0] for e in doc[0].get_fonts(full=True) if e[4] == "FA")
    pairs = [f"<{font.has_glyph(0x2022):04X}> <0020>"]  # the bullet reads as a space
    pairs += [f"<{font.has_glyph(ord(c)):04X}> <{ord(c):04X}>" for c in sorted(set("".join(LINES).replace(" ", "")))]
    cmap = ("/CIDInit /ProcSet findresource begin 12 dict begin begincmap /CMapName /Bad def /CMapType 2 def\n"
            "1 begincodespacerange <0000> <FFFF> endcodespacerange\n"
            f"{len(pairs)} beginbfchar\n" + "\n".join(pairs) + "\nendbfchar\nendcmap "
            "CMapName currentdict /CMap defineresource pop end end\n")
    _kind, value = doc.xref_get_key(xref, "ToUnicode")
    doc.update_stream(int(value.split()[0]), cmap.encode("ascii"))
    out = doc.tobytes(garbage=3, deflate=True)
    doc.close()
    return out


def test_no_ink_where_the_rewritten_paragraph_reads_a_space():
    document.open_bytes(_pdf(), name="tounicode.pdf")
    a = richtext.analyze(0)
    b = a["blocks"][0]
    # precondition: the paragraph is read with its words and its spaces, and nothing drawn reads as a space
    assert b["text"].split() == " ".join(LINES).split()
    with document.locked() as doc:
        assert not [c for s in doc[0].get_texttrace() for c in s["chars"] if c[0] == 32]
    new = [dict({k: s[k] for k in ("text", "size", "bold", "italic", "color")}, font=s["font_id"])
           for s in b["spans"]]
    for p in new:
        p["text"] = p["text"].replace("seul", "isolé")
    richtext.edit(0, rects(b), new, revision=a["revision"], align=b["align"], line_height=b.get("line_height"))
    inked = []
    with document.locked() as doc:
        page = doc[0]
        pix = page.get_pixmap(matrix=pymupdf.Matrix(ZOOM, ZOOM), colorspace=pymupdf.csGRAY, alpha=False)
        img = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.stride)[:, :pix.width]
        for span in page.get_texttrace():
            for ucs, _gid, _origin, bbox in span["chars"]:
                if ucs != 32:
                    continue
                r = pymupdf.Rect(bbox)
                inset = 0.2 * r.width
                x0, x1 = int((r.x0 + inset) * ZOOM), int((r.x1 - inset) * ZOOM)
                y0, y1 = int(r.y0 * ZOOM), int(r.y1 * ZOOM)
                if x1 > x0 and y1 > y0 and img[y0:y1, x0:x1].min() < 200:
                    inked.append(tuple(round(v, 1) for v in bbox))
    assert not inked, f"{len(inked)} spaces drawn with ink, first at {inked[:3]}"

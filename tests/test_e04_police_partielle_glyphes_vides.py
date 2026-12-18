"""Defect (security pass, closing of step 04): a new letter is written as an empty glyph.

A subset font often keeps its whole character map (cmap) and only empties the
outlines of the glyphs it does not use (glyph ids kept). For an embedded font that
is not an Identity-H font of the page itself (here a simple TrueType font with
WinAnsiEncoding, as many programs write), ``fonts.choose`` takes the path
``_buffer_plan``, which only asks ``Font.has_glyph`` (the cmap) and never checks
that the glyph has an outline. The new text is then written in the original font,
``substituted`` False, no warning: the letters missing from the subset are drawn
as nothing, while ``get_text`` reads them back (ToUnicode), so every check of the
engine passes.

Expected (recipe 8 and 9, property 7 of the pass): a letter the original font
cannot draw goes to a replacement font, said to the user; no letter of the new
text is replaced in silence by an empty glyph. The test asserts that every letter
of the new text written on the page leaves ink in the rendering.
"""

from __future__ import annotations

import struct

import pymupdf

from app.engine import document, textedit
from fixtures import e04_pdfs

LINE = "Objet Facture du mois"
NEW = "Zygote"  # Z, y and g are not in LINE: emptied in the subset


def _tables(buf: bytes) -> dict:
    count = struct.unpack(">H", buf[4:6])[0]
    out = {}
    for i in range(count):
        tag, _sum, off, length = struct.unpack(">4sIII", buf[12 + 16 * i: 28 + 16 * i])
        out[tag] = buf[off: off + length]
    return out


def _checksum(data: bytes) -> int:
    data += b"\0" * (-len(data) % 4)
    return sum(struct.unpack(f">{len(data) // 4}I", data)) & 0xFFFFFFFF


def emptied_subset(keep: str) -> bytes:
    """Arial whose glyphs are emptied except those of ``keep``; glyph ids and cmap kept."""
    with open(e04_pdfs.ARIAL, "rb") as fh:
        buf = fh.read()
    tables = _tables(buf)
    head = bytearray(tables[b"head"])
    n = struct.unpack(">H", tables[b"maxp"][4:6])[0]
    long_loca = struct.unpack(">h", head[50:52])[0] == 1
    fmt, step = (">I", 4) if long_loca else (">H", 2)
    loca = tables[b"loca"]
    offs = [struct.unpack(fmt, loca[step * i: step * (i + 1)])[0] * (1 if long_loca else 2)
            for i in range(n + 1)]
    font = pymupdf.Font(fontbuffer=buf)
    kept = {0} | {font.has_glyph(ord(c)) for c in keep}
    glyf, new_offs = bytearray(), []
    for gid in range(n):
        new_offs.append(len(glyf))
        if gid in kept:
            glyf += tables[b"glyf"][offs[gid]: offs[gid + 1]]
            glyf += b"\0" * (-len(glyf) % 4)
    new_offs.append(len(glyf))
    head[50:52] = struct.pack(">h", 1)
    head[8:12] = b"\0\0\0\0"
    tables[b"head"] = bytes(head)
    tables[b"glyf"] = bytes(glyf)
    tables[b"loca"] = b"".join(struct.pack(">I", o) for o in new_offs)
    tables.pop(b"DSIG", None)
    tags = sorted(tables)
    out = bytearray(buf[:4] + struct.pack(">H", len(tags)) + buf[6:12])
    offset = 12 + 16 * len(tags)
    body = bytearray()
    for tag in tags:
        data = tables[tag]
        out += struct.pack(">4sIII", tag, _checksum(data), offset + len(body), len(data))
        body += data + b"\0" * (-len(data) % 4)
    return bytes(out + body)


def subset_pdf() -> bytes:
    """A simple TrueType font, embedded as a subset (prefixed name), cmap kept whole."""
    doc = pymupdf.open()
    doc.new_page(width=595, height=842)
    page = doc[0]
    xref = page.insert_font(fontname="F0", fontbuffer=emptied_subset(LINE), set_simple=True)
    page.insert_text((72, 100), LINE, fontsize=12, fontname="F0")
    doc.xref_set_key(xref, "BaseFont", "/ABCDEF+ArialMT")
    return doc.tobytes(garbage=3, deflate=True)


def ink(page: pymupdf.Page, rect) -> int:
    pix = page.get_pixmap(clip=pymupdf.Rect(rect), matrix=pymupdf.Matrix(3, 3), alpha=False,
                          colorspace=pymupdf.csGRAY)
    return sum(1 for b in pix.samples if b < 128)


def drawn_by(buffer: bytes, text: str) -> int:
    doc = pymupdf.open()
    page = doc.new_page(width=200, height=60)
    page.insert_font(fontname="T0", fontbuffer=buffer)
    page.insert_text((10, 40), text, fontsize=24, fontname="T0")
    return ink(page, page.rect)


def test_letters_missing_from_a_subset_are_never_written_as_empty_glyphs():
    data = subset_pdf()
    # Precondition, read apart: the embedded font is a simple TrueType subset whose
    # cmap still knows Z, y, g but draws nothing for them, and draws "ote".
    src = pymupdf.open("pdf", data)
    entry = src[0].get_fonts(full=True)[0]
    assert entry[2] == "TrueType" and entry[3].startswith("ABCDEF+") and entry[1] == "ttf", entry
    embedded = src.extract_font(entry[0])[3]
    probe = pymupdf.Font(fontbuffer=embedded)
    assert all(probe.has_glyph(ord(c)) for c in NEW)
    assert drawn_by(embedded, "Zyg") == 0
    assert drawn_by(embedded, "ote") > 0

    document.open_bytes(data, name="subset.pdf")
    with document.locked() as doc:
        r = pymupdf.Rect([w for w in doc[0].get_text("words") if w[4] == "Facture"][0][:4])
    textedit.replace(0, [[(r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2]], NEW, document.info()["revision"])

    with document.locked() as doc:
        page = doc[0]
        hit = page.search_for(NEW)
        assert hit, page.get_text()
        letters = []
        for block in page.get_text("rawdict")["blocks"]:
            for line in block.get("lines", []):
                for span in line["spans"]:
                    for ch in span["chars"]:
                        if pymupdf.Rect(ch["bbox"]).intersects(hit[0]) and ch["c"].strip():
                            letters.append((ch["c"], span["font"], ink(page, ch["bbox"])))
    assert "".join(c for c, _f, _i in letters) == NEW, letters
    blank = [(c, f) for c, f, i in letters if i == 0]
    assert not blank, f"letters written as empty glyphs, without any warning: {blank} (all: {letters})"

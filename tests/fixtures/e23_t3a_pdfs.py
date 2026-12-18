"""PDF of step 23, tour 3, lot A: a simple TrueType subset font with codes of its own.

As ReportLab writes a subset of a TrueType font (``AAAAAA+DejaVuSans``): a simple
TrueType font (not Type 0), no ``/Encoding``, ``/FirstChar 0`` ``/LastChar 127``, one
byte codes chosen by the producer (not Unicode), a ``(1, 0)`` cmap from these codes
to the glyphs, and a ``ToUnicode`` table of the letters kept. The glyphs come from
Arial of Windows, under a name of its own; nothing is taken from a file of the user.
"""

from __future__ import annotations

import io
import os

import pymupdf
from fontTools import subset
from fontTools.ttLib import TTFont, newTable
from fontTools.ttLib.tables._c_m_a_p import cmap_format_0

ARIAL = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts", "arial.ttf")
BASEFONT = "AAAAAA+E23Sans"
# Letters kept in the subset: no "ù" (nor any other letter of the paragraph test).
ALPHABET = " 0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ,.:éèàçê"
LINES = ["Fait à Lyon, le 26 octobre 2026.", "Objet : relevé des comptes."]
SIZE = 14.0


def codes() -> dict:
    """char -> code of the producer: 1, 2, 3... in the order of ``ALPHABET``, never its code point."""
    return {c: i + 1 for i, c in enumerate(ALPHABET)}


def subset_font() -> tuple[bytes, dict, float]:
    """The subset font file, the width (/ 1000) of each code, and the width of code 0."""
    font = TTFont(ARIAL)
    options = subset.Options()
    options.notdef_outline = True
    options.name_IDs = ["*"]
    options.drop_tables += ["DSIG", "meta"]
    sub = subset.Subsetter(options)
    sub.populate(unicodes=[ord(c) for c in ALPHABET])
    sub.subset(font)
    best = font.getBestCmap()
    table = cmap_format_0(0)
    table.platformID, table.platEncID, table.language = 1, 0, 0
    table.cmap = {code: best[ord(c)] for c, code in codes().items()}
    font["cmap"] = newTable("cmap")
    font["cmap"].tableVersion = 0
    font["cmap"].tables = [table]
    upem = font["head"].unitsPerEm
    widths = {code: font["hmtx"][best[ord(c)]][0] * 1000 / upem for c, code in codes().items()}
    notdef = font["hmtx"][".notdef"][0] * 1000 / upem
    out = io.BytesIO()
    font.save(out)
    return out.getvalue(), widths, notdef


def _tounicode() -> bytes:
    entries = [f"<{code:02X}> <{ord(c):04X}>" for c, code in codes().items()]
    return ("/CIDInit /ProcSet findresource begin\n12 dict begin\nbegincmap\n"
            "/CMapName /E23Sans def\n/CMapType 2 def\n1 begincodespacerange\n<00> <7F>\n"
            f"endcodespacerange\n{len(entries)} beginbfchar\n" + "\n".join(entries)
            + "\nendbfchar\nendcmap\nCMapName currentdict /CMap defineresource pop\nend\nend\n").encode("ascii")


def simple_subset_pdf() -> bytes:
    """A page whose lines ``LINES`` are written in the simple TrueType subset ``BASEFONT``."""
    data, widths, notdef = subset_font()
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    file_xref = doc.get_new_xref()
    doc.update_object(file_xref, f"<< /Length1 {len(data)} >>")
    doc.update_stream(file_xref, data)
    desc = doc.get_new_xref()
    doc.update_object(desc, f"<< /Type /FontDescriptor /FontName /{BASEFONT} /Flags 4 "
                            f"/FontBBox [-665 -325 2000 1040] /ItalicAngle 0 /Ascent 905 /Descent -212 "
                            f"/CapHeight 716 /StemV 87 /FontFile2 {file_xref} 0 R >>")
    uni = doc.get_new_xref()
    doc.update_object(uni, "<<>>")
    doc.update_stream(uni, _tounicode())
    w = " ".join(f"{widths.get(code, notdef):.4f}" for code in range(128))
    font = doc.get_new_xref()
    doc.update_object(font, f"<< /Type /Font /Subtype /TrueType /BaseFont /{BASEFONT} /FirstChar 0 "
                            f"/LastChar 127 /Widths [{w}] /FontDescriptor {desc} 0 R /ToUnicode {uni} 0 R >>")
    doc.xref_set_key(page.xref, "Resources", f"<< /Font << /F1 {font} 0 R >> >>")
    table = codes()
    ops = []
    for i, line in enumerate(LINES):
        hexa = "".join(f"{table[c]:02x}" for c in line)
        ops.append(f"BT /F1 {SIZE} Tf 72 {742 - 24 * i} Td <{hexa}> Tj ET")
    content = doc.get_new_xref()
    doc.update_object(content, "<<>>")
    doc.update_stream(content, "\n".join(ops).encode("ascii"))
    doc.xref_set_key(page.xref, "Contents", f"{content} 0 R")
    return doc.tobytes(garbage=3, deflate=True)

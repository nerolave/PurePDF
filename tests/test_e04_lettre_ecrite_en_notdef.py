"""Defect (security pass, tour 3 of step 04): a letter the font cannot draw is written as the .notdef box.

An Identity-H font of the page is reused when its ``ToUnicode`` table knows every
letter of the new text and ``fonts._drawn`` finds an outline for each glyph. The
glyph id comes from ``fonts._cid_to_gid``: a CID that the ``CIDToGIDMap`` stream
sends to glyph 0 (a subset that renumbers its glyphs maps every unused CID to 0)
gives glyph 0, the ``.notdef`` glyph, which has an outline (a box) in Arial. The
font is then reused, the new letters are drawn as boxes, the ink check of ``run()``
sees ink, ``get_text`` reads the letters back through the ``ToUnicode`` table:
no replacement font, no warning, the text shown is not the text typed.

Expected (recipe 8 and 9, property 7 of the pass, defect B11 closed this tour): a
letter that the original font sends to glyph 0 is not "in" the font; the text goes
to a replacement font (said to the user) or is refused, never drawn as ``.notdef``.
"""

from __future__ import annotations

import re

import pymupdf

from app.engine import document, textedit
from fixtures import e04_pdfs

LINE = "Objet Facture du mois"
NEW = "Zygote"  # Z, y and g are not in LINE: their CIDs go to glyph 0


def notdef_pdf() -> bytes:
    """Arial Identity-H whose CIDToGIDMap keeps the glyphs of LINE and sends every other CID to 0."""
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    fx = page.insert_font(fontname="F0", fontfile=e04_pdfs.ARIAL)
    page.insert_text((72, 100), LINE, fontsize=12, fontname="F0")
    desc = int(doc.xref_get_key(fx, "DescendantFonts")[1].strip("[]").split()[0])
    font = pymupdf.Font(fontfile=e04_pdfs.ARIAL)
    mapping = bytearray(2 * font.glyph_count)
    for c in set(LINE):
        g = font.has_glyph(ord(c))
        mapping[2 * g:2 * g + 2] = g.to_bytes(2, "big")
    mx = doc.get_new_xref()
    doc.update_object(mx, "<<>>")
    doc.update_stream(mx, bytes(mapping))
    doc.xref_set_key(desc, "CIDToGIDMap", f"{mx} 0 R")
    return doc.tobytes(garbage=3, deflate=True)


def gray(page: pymupdf.Page, clip) -> pymupdf.Pixmap:
    return page.get_pixmap(clip=clip, matrix=pymupdf.Matrix(4, 4), alpha=False,
                           colorspace=pymupdf.csGRAY)


def test_a_letter_sent_to_glyph_0_is_never_drawn_as_the_notdef_box():
    data = notdef_pdf()
    # Precondition, read apart: the line reads and draws as LINE; the ToUnicode table
    # knows the CID of Z, and the CIDToGIDMap sends that CID to glyph 0.
    src = pymupdf.open("pdf", data)
    assert src[0].get_text().replace("\xa0", " ").strip() == LINE
    entry = src[0].get_fonts(full=True)[0]
    assert entry[2] == "Type0" and entry[5] == "Identity-H", entry
    desc = int(re.search(r"(\d+) 0 R", src.xref_object(entry[0])
                         .split("DescendantFonts")[1]).group(1))
    cmap_gid = src.xref_stream(int(src.xref_get_key(desc, "CIDToGIDMap")[1].split()[0]))
    tounicode = src.xref_stream(int(src.xref_get_key(entry[0], "ToUnicode")[1].split()[0])).decode("latin-1")
    cid_z = pymupdf.Font(fontfile=e04_pdfs.ARIAL).has_glyph(ord("Z"))
    assert re.search(rf"<0*{cid_z:x}>\s*<005[aA]>", tounicode) or "bfrange" in tounicode
    assert cmap_gid[2 * cid_z: 2 * cid_z + 2] == b"\0\0"

    document.open_bytes(data, name="notdef.pdf")
    with document.locked() as doc:
        r = pymupdf.Rect([w for w in doc[0].get_text("words") if w[4] == "Facture"][0][:4])
    result = textedit.replace(0, [[(r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2]], NEW,
                              document.info()["revision"])

    with document.locked() as doc:
        page = doc[0]
        hit = page.search_for(NEW)
        assert hit, page.get_text()
        clip = hit[0]
        drawn = gray(page, clip)
        origin = [ch["origin"] for b in page.get_text("rawdict")["blocks"]
                  for line in b.get("lines", []) for s in line["spans"] for ch in s["chars"]
                  if pymupdf.Rect(ch["bbox"]).intersects(clip) and ch["c"] == NEW[0]][0]
    # The same text drawn by Arial at the same place: what the user typed.
    ref = pymupdf.open()
    rp = ref.new_page(width=595, height=842)
    rp.insert_font(fontname="R0", fontfile=e04_pdfs.ARIAL)
    rp.insert_text(origin, NEW, fontsize=result["size"], fontname="R0")
    expected = gray(rp, clip)
    total = len(drawn.samples)
    assert total == len(expected.samples)
    differing = sum(1 for a, b in zip(drawn.samples, expected.samples) if abs(a - b) > 96)
    drawn = expected = None  # keep the pixels out of the failure report
    assert differing < 0.02 * total, (
        f"the new text {NEW!r} is not drawn as typed ({differing} of {total} pixels "
        f"differ from Arial), font {result['font']!r}, substituted={result['substituted']}: "
        f"the letters missing from the font are drawn as the .notdef box, without any warning")

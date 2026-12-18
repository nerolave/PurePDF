"""PDF files of the step 04 tests (text correction), built by PyMuPDF.

Fonts: the Base 14 fonts of PyMuPDF and Arial of C:\\Windows\\Fonts; nothing is
downloaded. ``CASES`` lists, for each file of point 1 of the recipe, the builder,
the word to correct and its page.
"""

from __future__ import annotations

import os

import pymupdf

ARIAL = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts", "arial.ttf")
RED = (0.8, 0.1, 0.1)


def _save(doc: pymupdf.Document) -> bytes:
    data = doc.tobytes(garbage=3, deflate=True)
    doc.close()
    return data


def _lines(page: pymupdf.Page, fontname: str, color=(0, 0, 0)) -> None:
    """Three tight lines (12 pt apart at 12 pt): the middle one holds the word."""
    page.insert_text((72, 88), "Ligne au-dessus serrée", fontsize=12, fontname=fontname)
    page.insert_text((72, 100), "Objet Facture du mois", fontsize=12, fontname=fontname,
                     color=color)
    page.insert_text((72, 112), "Ligne au-dessous serrée", fontsize=12, fontname=fontname)


def base14_pdf() -> bytes:
    """Helvetica, not embedded."""
    doc = pymupdf.open()
    doc.new_page(width=595, height=842)
    _lines(doc[0], "helv")
    return _save(doc)


def arial_full_pdf() -> bytes:
    """Arial embedded whole (no subset)."""
    doc = pymupdf.open()
    doc.new_page(width=595, height=842)
    page = doc[0]
    page.insert_font(fontname="F0", fontfile=ARIAL)
    _lines(page, "F0", color=RED)
    return _save(doc)


def arial_subset_pdf() -> bytes:
    """Arial reduced to the letters it shows (name prefixed ABCDEF+)."""
    doc = pymupdf.open("pdf", arial_full_pdf())
    doc.subset_fonts()
    return _save(doc)


def cff_full_pdf() -> bytes:
    """Nimbus Roman (a CFF font shipped with PyMuPDF) embedded whole."""
    doc = pymupdf.open()
    doc.new_page(width=595, height=842)
    page = doc[0]
    page.insert_font(fontname="F0", fontbuffer=pymupdf.Font("tiro").buffer)
    _lines(page, "F0")
    return _save(doc)


def cff_subset_pdf() -> bytes:
    """Nimbus Roman reduced to the letters it shows (name prefixed ABCDEF+)."""
    doc = pymupdf.open("pdf", cff_full_pdf())
    doc.subset_fonts()
    return _save(doc)


def repeated_pdf() -> bytes:
    """The same word twice on the page."""
    doc = pymupdf.open()
    doc.new_page(width=595, height=842)
    page = doc[0]
    page.insert_text((72, 100), "Total partiel", fontsize=14, fontname="helv")
    page.insert_text((72, 300), "Total général", fontsize=14, fontname="helv")
    return _save(doc)


def decorated_pdf() -> bytes:
    """A coloured word on a coloured fill, between two strokes, next to an image."""
    doc = pymupdf.open()
    doc.new_page(width=595, height=842)
    page = doc[0]
    page.draw_rect(pymupdf.Rect(60, 180, 300, 215), color=None, fill=(1, 0.95, 0.6))
    page.draw_line((60, 182), (300, 182), color=(0, 0, 0), width=1)  # table border
    page.draw_line((60, 204), (300, 204), color=(0, 0, 1), width=1)  # underline
    page.insert_text((72, 200), "Remise accordée", fontsize=14, fontname="helv",
                     color=(0, 0.4, 0))
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 20, 20), 0)
    pix.set_rect(pix.irect, (40, 90, 200))
    page.insert_image(pymupdf.Rect(310, 180, 345, 215), pixmap=pix)
    return _save(doc)


def amount_pdf() -> bytes:
    """An amount of several words, in Arial (Helvetica of PyMuPDF has no euro sign)."""
    doc = pymupdf.open()
    doc.new_page(width=595, height=842)
    page = doc[0]
    page.insert_font(fontname="F0", fontfile=ARIAL)
    page.insert_text((72, 150), "Montant : 1 234,56 € TTC", fontsize=12, fontname="F0")
    return _save(doc)


def rotated_pdf() -> bytes:
    """A page rotated by 90 degrees whose word reads straight on screen."""
    doc = pymupdf.open()
    doc.new_page(width=595, height=842)
    page = doc[0]
    page.set_rotation(90)
    page.insert_text((300, 700), "Tourné ici", fontsize=16, fontname="helv", rotate=90)
    return _save(doc)


def xobject_pdf() -> bytes:
    """A word inside a form XObject."""
    src = pymupdf.open()
    src.new_page(width=300, height=100)
    src[0].insert_text((20, 50), "Formulaire voisin", fontsize=14, fontname="helv")
    doc = pymupdf.open()
    doc.new_page(width=595, height=842)
    doc[0].show_pdf_page(pymupdf.Rect(72, 300, 372, 400), src, 0)
    src.close()
    return _save(doc)


NO_TOUNICODE_WORD = "Secret"


def no_tounicode_pdf() -> bytes:
    """A word in an Identity-H font with no ToUnicode, whose codes are no characters.

    Removing /ToUnicode alone is not enough: MuPDF then reads each CID as a
    character. The CIDs are therefore taken in the surrogate range (U+D800...),
    mapped to the glyphs by /CIDToGIDMap, and the extraction gives U+FFFD.
    """
    doc = pymupdf.open()
    doc.new_page(width=595, height=842)
    page = doc[0]
    page.insert_text((72, 200), "Autre mot", fontsize=12, fontname="helv")
    fx = page.insert_font(fontname="F0", fontfile=ARIAL)
    font = pymupdf.Font(fontfile=ARIAL)
    base = 0xD800
    letters = sorted(set(NO_TOUNICODE_WORD))
    cid_of = {c: base + i for i, c in enumerate(letters)}
    mapping = bytearray(2 * (base + len(letters)))
    for c, cid in cid_of.items():
        mapping[2 * cid:2 * cid + 2] = font.has_glyph(ord(c)).to_bytes(2, "big")
    desc = int(doc.xref_get_key(fx, "DescendantFonts")[1].strip("[]").split()[0])
    mx = doc.get_new_xref()
    doc.update_object(mx, "<<>>")
    doc.update_stream(mx, bytes(mapping))
    doc.xref_set_key(desc, "CIDToGIDMap", f"{mx} 0 R")
    widths = " ".join(str(round(font.glyph_advance(ord(c)) * 1000)) for c in letters)
    doc.xref_set_key(desc, "W", f"[{base} [{widths}]]")
    doc.xref_set_key(fx, "ToUnicode", "null")
    codes = "".join(f"{cid_of[c]:04x}" for c in NO_TOUNICODE_WORD)
    x = doc.get_new_xref()
    doc.update_object(x, "<<>>")
    doc.update_stream(x, f"q BT /F0 14 Tf 1 0 0 1 72 700 Tm <{codes}> Tj ET Q".encode())
    kind, val = doc.xref_get_key(page.xref, "Contents")
    inner = val.strip()[1:-1] if kind == "array" else val
    doc.xref_set_key(page.xref, "Contents", f"[{inner} {x} 0 R]")
    return _save(doc)


def oblique_pdf() -> bytes:
    """A word written at 30 degrees: neither horizontal nor vertical."""
    doc = pymupdf.open()
    doc.new_page(width=595, height=842)
    page = doc[0]
    page.insert_text((150, 300), "Penché", fontsize=14, fontname="helv",
                     morph=(pymupdf.Point(150, 300), pymupdf.Matrix(30)))
    page.insert_text((72, 500), "Droit", fontsize=14, fontname="helv")
    return _save(doc)


# name -> (builder, word to correct, page number); point 6 and 12 run on each.
CASES = {
    "base14": (base14_pdf, "Facture", 0),
    "arial_full": (arial_full_pdf, "Facture", 0),
    "arial_subset": (arial_subset_pdf, "Facture", 0),
    "repeated": (repeated_pdf, "Total", 0),
    "decorated": (decorated_pdf, "Remise", 0),
    "amount": (amount_pdf, "234,56", 0),
    "rotated": (rotated_pdf, "Tourné", 0),
    "xobject": (xobject_pdf, "Formulaire", 0),
}


def displayed_point(data: bytes, word: str, nth: int = 0, page_no: int = 0) -> tuple:
    """Centre of ``word`` on the displayed (rotated) page, in points, and the displayed width.

    The end-to-end tests click there on #page-image, scaled to its size.
    """
    doc = pymupdf.open("pdf", data)
    page = doc[page_no]
    hits = [w for w in page.get_text("words") if w[4] == word]
    r = pymupdf.Rect(hits[nth][:4])
    p = pymupdf.Point((r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2) * page.rotation_matrix
    width = page.rect.width
    doc.close()
    return p.x, p.y, width

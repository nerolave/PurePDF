"""PDF files of the tests of lot M1 of step 25 (engine of the text), built by PyMuPDF."""

from __future__ import annotations

import pymupdf


def _save(doc: pymupdf.Document) -> bytes:
    data = doc.tobytes(garbage=3, deflate=True)
    doc.close()
    return data


def condensed_pdf(tz: float = 50, rotation: int = 0) -> bytes:
    """« Objet Facture du mois » in Helvetica 12 under a horizontal scaling ``tz Tz`` (a
    condensed text), between two lines printed at 100 %."""
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    page.insert_text((72, 88), "Ligne au-dessus", fontsize=12, fontname="helv")
    page.insert_text((72, 112), "Ligne au-dessous", fontsize=12, fontname="helv")
    xref = doc.get_new_xref()
    doc.update_object(xref, "<<>>")
    doc.update_stream(xref, f"BT /helv 12 Tf {tz} Tz 72 742 Td (Objet Facture du mois) Tj ET".encode())
    kind, value = doc.xref_get_key(page.xref, "Contents")
    inner = value.strip()[1:-1] if kind == "array" else value
    doc.xref_set_key(page.xref, "Contents", f"[{inner} {xref} 0 R]")
    page.set_rotation(rotation)
    return _save(doc)


def fake_bold_pdf(text: str = "Contrat de location signe", shift: float = 0.3,
                  size: float = 12) -> bytes:
    """``text`` printed twice on the same baseline, the second ``shift`` pt to the right
    (the fake bold of some programs), between two lines printed once."""
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    page.insert_text((72, 80), "Ligne au-dessus", fontsize=size, fontname="helv")
    for dx in (0.0, shift):
        page.insert_text((72 + dx, 100), text, fontsize=size, fontname="helv")
    page.insert_text((72, 120), "Ligne au-dessous", fontsize=size, fontname="helv")
    return _save(doc)


def image_text_pdf(mode: int = 7, under: bool = False, rotation: int = 0) -> bytes:
    """« Facture du mois » in Helvetica 12 at (20, 100) on a 300 x 200 page, with a grey
    image over Rect(10, 80, 290, 110): the text in render mode ``mode`` drawn after the
    image (``under`` False), or drawn before it, so the image covers it (``under`` True)."""
    doc = pymupdf.open()
    page = doc.new_page(width=300, height=200)
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 60, 20), False)
    pix.clear_with(230)
    page.insert_font(fontname="helv")
    xref = doc.get_new_xref()
    doc.update_object(xref, "<<>>")
    doc.update_stream(xref, f"BT /helv 12 Tf {mode} Tr 20 100 Td (Facture du mois) Tj ET".encode())
    if under:
        page.set_contents(xref)
        page.insert_image(pymupdf.Rect(10, 80, 290, 110), pixmap=pix, keep_proportion=False)
    else:
        page.insert_image(pymupdf.Rect(10, 80, 290, 110), pixmap=pix, keep_proportion=False)
        kind, value = doc.xref_get_key(page.xref, "Contents")
        inner = value.strip()[1:-1] if kind == "array" else value
        doc.xref_set_key(page.xref, "Contents", f"[{inner} {xref} 0 R]")
    page.set_rotation(rotation)
    return _save(doc)


SPACELESS_LINES = ["Paragraphe sans aucune espace dans", "la police partielle, chaque mot posé",
                   "seul par le logiciel qui exporte."]


def spaceless_subset_pdf() -> bytes:
    """A paragraph in Arial, each word placed alone (no space written), the font then cut
    by ``subset_fonts``: its ToUnicode has no U+0020 but has U+00A0, as the probe of
    B35 of step 07 built it (needs the Arial of Windows)."""
    arial = "C:/Windows/Fonts/arial.ttf"
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    page.insert_font(fontname="FA", fontfile=arial)
    font = pymupdf.Font(fontfile=arial)
    y = 120
    for line in SPACELESS_LINES:
        x = 72
        for word in line.split(" "):
            page.insert_text((x, y), word, fontsize=12, fontname="FA")
            x += font.text_length(word + " ", fontsize=12)
        y += 18
    doc.subset_fonts()
    return _save(doc)

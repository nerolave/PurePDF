"""PDF files of step 53 (ranges and stamps), built by PyMuPDF; ``echantillons/`` never serves.

* ``long_pdf(n)``: ``n`` A4 pages, each carrying « Feuille k » (k from 1).
* ``mixed_pdf()``: formats and rotations mixed, the page boxes and objects a stamp must
  respect (``MIXED`` names each page): A4 portrait, A4 landscape, A3, a tiny page, the
  four rotations, a CropBox moved off the origin, a page with its own transparency group,
  a form field, a link, bookmarks and a page without text.
* ``no_copy_pdf()``: a PDF whose restrictions forbid the copy, owner password unknown.
"""

from __future__ import annotations

import pymupdf

A4 = (595, 842)
A3 = (842, 1191)
OWNER = "e53-owner"

# (label, width, height, rotation, cropbox or None) of the pages of mixed_pdf, in order
MIXED = [
    ("a4", *A4, 0, None),
    ("paysage", A4[1], A4[0], 0, None),
    ("a3", *A3, 0, None),
    ("minuscule", 40, 30, 0, None),
    ("r90", *A4, 90, None),
    ("r180", *A4, 180, None),
    ("r270", *A4, 270, None),
    ("recadree", *A4, 0, (100, 150, 500, 650)),
    ("groupe", *A4, 0, None),
    ("formulaire", *A4, 0, None),
    ("vide", *A4, 0, None),
]


def long_pdf(n: int = 300) -> bytes:
    doc = pymupdf.open()
    for k in range(n):
        page = doc.new_page(width=A4[0], height=A4[1])
        page.insert_text((72, 120), f"Feuille {k + 1}", fontsize=24)
    data = doc.tobytes(garbage=3, deflate=True)
    doc.close()
    return data


def mixed_pdf() -> bytes:
    doc = pymupdf.open()
    for label, w, h, rotation, crop in MIXED:
        page = doc.new_page(width=w, height=h)
        if label != "vide":
            page.insert_text((20 if label == "minuscule" else 150, 20 if label == "minuscule" else 400),
                             label, fontsize=8 if label == "minuscule" else 24)
        if crop is not None:
            page.set_cropbox(pymupdf.Rect(crop))
        if rotation:
            page.set_rotation(rotation)
        if label == "groupe":
            page.draw_rect(pymupdf.Rect(100, 300, 400, 500), color=None, fill=(0.2, 0.5, 0.9),
                           fill_opacity=0.5)
            doc.xref_set_key(page.xref, "Group", "<</Type/Group/S/Transparency/CS/DeviceRGB>>")
        if label == "formulaire":
            widget = pymupdf.Widget()
            widget.field_name = "nom"
            widget.field_type = pymupdf.PDF_WIDGET_TYPE_TEXT
            widget.rect = pymupdf.Rect(72, 300, 300, 330)
            widget.field_value = "Dupont"
            page.add_widget(widget)
            page.insert_link({"kind": pymupdf.LINK_GOTO, "from": pymupdf.Rect(72, 400, 200, 420),
                              "page": 0, "to": pymupdf.Point(0, 0)})
    doc.set_toc([[1, "Début", 1], [1, "Formulaire", len(MIXED) - 1]])
    data = doc.tobytes(garbage=3, deflate=True)
    doc.close()
    return data


def index_of(label: str) -> int:
    return next(i for i, item in enumerate(MIXED) if item[0] == label)


def no_copy_pdf() -> bytes:
    doc = pymupdf.open()
    for k in range(3):
        doc.new_page(width=A4[0], height=A4[1]).insert_text((72, 120), f"Secret {k + 1}", fontsize=24)
    perms = pymupdf.PDF_PERM_PRINT | pymupdf.PDF_PERM_ACCESSIBILITY
    data = doc.tobytes(encryption=pymupdf.PDF_ENCRYPT_AES_256, owner_pw=OWNER, user_pw="",
                       permissions=perms)
    doc.close()
    return data

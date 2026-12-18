"""PDFs of step 28 (a text of the tool Texte that would leave the page).

``turned_pdf``: four A4 pages turned by 0, 90, 180 and 270 degrees, then a fifth page upright
whose CropBox (the visible area) is smaller than its MediaBox, each with a line of black text
so that the page is not blank.
"""

from __future__ import annotations

import pymupdf

ROTATIONS = (0, 90, 180, 270)
CROPPED = 4  # the page whose visible area is the CropBox [60 80 535 762] of an A4 MediaBox
CROP = (60, 80, 535, 762)


def turned_pdf() -> bytes:
    doc = pymupdf.open()
    for rotation in ROTATIONS:
        page = doc.new_page(width=595, height=842)
        page.insert_text((60, 120), f"Page tournee de {rotation}", fontsize=12)
        page.set_rotation(rotation)
    page = doc.new_page(width=595, height=842)
    page.insert_text((100, 150), "Page recadree", fontsize=12)
    page.set_cropbox(pymupdf.Rect(*CROP))
    data = doc.tobytes(garbage=3, deflate=True)
    doc.close()
    return data

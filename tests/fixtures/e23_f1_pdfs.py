"""PDF of lot F1 of step 23."""

from __future__ import annotations

import pymupdf

# RT2: a square box drawn 30 pt from the top of an A4 page (center, side), unrotated points
TOP_BOX = ((300.0, 30.0), 12.0)


def top_box_pdf() -> bytes:
    """One A4 page: a square box to tick in the first 60 points of the page, its label beside it."""
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    (cx, cy), side = TOP_BOX
    page.draw_rect(pymupdf.Rect(cx - side / 2, cy - side / 2, cx + side / 2, cy + side / 2),
                   color=(0, 0, 0), width=0.8)
    page.insert_text((cx + side / 2 + 6, cy + 4), "Case du haut", fontsize=11, fontname="helv")
    page.insert_text((72, 200), "Corps du formulaire.", fontsize=11, fontname="helv")
    data = doc.tobytes()
    doc.close()
    return data

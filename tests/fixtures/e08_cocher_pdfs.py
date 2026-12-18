"""PDF of the tool "Cocher" (step 08, point 26): a form to print, boxes only drawn, no field.

The question "Nature : Résidence principale / Résidence secondaire / Parts de SCI"
is written twice: with three round boxes, then with three square ones; another page
holds no shape. Every box is a stroked path of the page content, no AcroForm field.
``BOXES`` gives, per page, the kind, the center and the side of each box (unrotated
points), for the tests to check a mark against.
"""

from __future__ import annotations

import pymupdf

OPTIONS = ("Résidence principale", "Résidence secondaire", "Parts de SCI")
WIDTH, HEIGHT = 595, 842

# page -> [(kind, (cx, cy), side)]
BOXES = {
    0: [("circle", (90.0, 200.0), 12.0), ("circle", (260.0, 200.0), 12.0), ("circle", (430.0, 200.0), 12.0)],
    1: [("square", (90.0, 200.0), 11.0), ("square", (260.0, 200.0), 11.0), ("square", (430.0, 200.0), 11.0)],
    2: [],
}


def _question(page: pymupdf.Page, kind: str, boxes) -> None:
    page.insert_text((72, 160), "Nature :", fontsize=14, fontname="helv")
    for (_kind, (cx, cy), side), label in zip(boxes, OPTIONS):
        if kind == "circle":
            page.draw_circle((cx, cy), side / 2, color=(0, 0, 0), width=0.8)
        else:
            page.draw_rect(pymupdf.Rect(cx - side / 2, cy - side / 2, cx + side / 2, cy + side / 2),
                           color=(0, 0, 0), width=0.8)
        page.insert_text((cx + side / 2 + 6, cy + 4), label, fontsize=11, fontname="helv")
    # a large frame around the question: not a box to tick (too large)
    page.draw_rect(pymupdf.Rect(60, 140, 540, 230), color=(0.5, 0.5, 0.5), width=0.5)


def form_pdf(rotation: int = 0) -> bytes:
    """Page 1 round boxes, page 2 square boxes, page 3 no shape; every page turned by ``rotation``."""
    doc = pymupdf.open()
    for page_no in range(3):
        page = doc.new_page(width=WIDTH, height=HEIGHT)
        page.insert_text((72, 100), f"Page {page_no + 1}", fontsize=20, fontname="helv")
        if BOXES[page_no]:
            _question(page, BOXES[page_no][0][0], BOXES[page_no])
        else:
            page.insert_text((72, 200), "Aucune case sur cette page.", fontsize=11, fontname="helv")
        if rotation:
            page.set_rotation(rotation)
    data = doc.tobytes()
    doc.close()
    return data


def rotated_pdf() -> bytes:
    """The same form, every page turned by 90 degrees."""
    return form_pdf(rotation=90)

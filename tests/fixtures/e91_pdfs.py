"""Step 91: made up tables turned into scans."""

from __future__ import annotations

import math

import pymupdf

XS = [70, 200, 300, 400, 520]
HEAD = ["Support", "Date", "Cours", "Montant"]
ROWS = [["Fonds Azur", "03/02/2031", "12,50", "1 250,00"],
        ["Fonds Brume", "04/02/2031", "18,10", "4 055,00"],
        ["Fonds Cime", "05/02/2031", "101,00", "2 020,00"],
        ["Fonds Dune", "06/02/2031", "77,25", "7 725,00"]]
TITLE = "Relevé des opérations de la période demandée par le client"


def draw(page, rows=None, top=200, lines=True, dark=False, step=26):
    page.insert_text((XS[0], top - 60), TITLE, fontsize=12)
    page.insert_text((XS[0], top - 40), "Ce document est une page inventée pour la lecture des tableaux.", fontsize=11)
    rows = rows or [HEAD, *ROWS]
    bottom = top + step * len(rows)
    if dark:
        page.draw_rect((XS[0], top, XS[-1], top + step), fill=(0.1, 0.2, 0.45), color=None)
    if lines:
        for n in range(len(rows) + 1):
            page.draw_line((XS[0], top + step * n), (XS[-1], top + step * n), width=0.8)
        for x in XS:
            page.draw_line((x, top), (x, bottom), width=0.8)
    for n, row in enumerate(rows):
        for x, text in zip(XS, row):
            if text:
                page.insert_text((x + 6, top + step * n + 17), text, fontsize=11,
                                 color=(1, 1, 1) if dark and n == 0 else (0, 0, 0))
    return bottom


def picture(drawing, dpi=200):
    with pymupdf.open() as doc:
        page = doc.new_page(width=595, height=842)
        drawing(page)
        return page.get_pixmap(dpi=dpi, colorspace=pymupdf.csGRAY)


def scan(pix, turn=0) -> bytes:
    """A page made of the picture alone."""
    k = 72 / 200
    with pymupdf.open() as doc:
        wide, high = pix.width * k, pix.height * k
        page = doc.new_page(width=high if turn % 180 else wide, height=wide if turn % 180 else high)
        page.insert_image(page.rect, pixmap=pix, rotate=turn)
        return doc.tobytes(deflate=True)


def hand(page):
    """The table with strokes no one can read in its cells."""
    draw(page, [["", "", "", ""]] * 5)
    for r in range(5):
        for c, x in enumerate(XS[:-1]):
            y = 200 + 26 * r + 14
            page.draw_polyline([(x + 10 + t, y + 5 * math.sin(t * (0.5 + 0.13 * c) + r) * math.cos(t * 0.31 + c))
                                for t in range(0, 60)], width=1)

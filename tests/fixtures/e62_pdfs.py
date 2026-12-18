"""PDF of step 62 (export as text, Markdown and HTML), made by PyMuPDF.

``report_pdf()``: three A4 pages.
  Page 1: a header and a footer repeated on pages 1 and 2, a title (24 pt bold), a subtitle
  (16 pt), a paragraph with a bold and an italic word, accents and French quotes, a word with
  the ligature U+FB01 (Arial of Windows), a bulleted and a numbered list, two columns
  (« Gauche » left, « Droite » right, the left one lower on the page), a ruled table.
  Page 2: the same header and footer, a paragraph, a small PNG image.
  Page 3: a scanned page without any text (one image over the page).
``plain_pdf(n)``: ``n`` pages of a short paragraph each, no image.
"""

from __future__ import annotations

import os

import pymupdf

A4 = (595, 842)
HEADER = "Société Exemple, rapport interne"
FOOTER = "Document confidentiel"
ARIAL = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts", "arial.ttf")
TABLE = [["Produit", "Prix", "Stock"], ["Crème", "12", "4"], ["Thé vert", "7", "30"]]


def png(width: int = 40, height: int = 30, rgb=(200, 40, 40)) -> bytes:
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, width, height), False)
    pix.set_rect(pix.irect, rgb)
    return pix.tobytes("png")


def _edges(page: pymupdf.Page) -> None:
    page.insert_text((50, 40), HEADER, fontsize=9)
    page.insert_text((50, 815), FOOTER, fontsize=9)


def report_pdf() -> bytes:
    doc = pymupdf.open()
    p = doc.new_page(width=A4[0], height=A4[1])
    _edges(p)
    p.insert_text((50, 100), "Rapport annuel", fontsize=24, fontname="hebo")
    p.insert_text((50, 135), "Résultats du semestre", fontsize=16, fontname="helv")
    y = 170
    x = p.insert_text((50, y), "Un mot ", fontsize=11)
    p.insert_text((90, y), "important", fontsize=11, fontname="hebo")
    p.insert_text((145, y), "et un mot", fontsize=11)
    p.insert_text((195, y), "penché", fontsize=11, fontname="heit")
    p.insert_text((240, y), "dans la phrase.", fontsize=11)
    del x
    p.insert_text((50, 190), "L'élève a dit « déjà vu » à l'école.", fontsize=11)
    p.insert_font(fontname="arial", fontfile=ARIAL)
    p.insert_text((50, 210), "La \ufb01n du texte.", fontsize=11, fontname="arial")
    p.insert_text((50, 240), "• Premier point", fontsize=11)
    p.insert_text((50, 255), "• Second point", fontsize=11)
    p.insert_text((50, 280), "1. Étape une", fontsize=11)
    p.insert_text((50, 295), "2. Étape deux", fontsize=11)
    # two columns: the left one goes lower than the first line of the right one
    for k, text in enumerate(["Gauche premier.", "Gauche deuxième.", "Gauche troisième."]):
        p.insert_text((50, 340 + 15 * k), text, fontsize=11)
    for k, text in enumerate(["Droite premier.", "Droite deuxième."]):
        p.insert_text((330, 340 + 15 * k), text, fontsize=11)
    # a ruled table
    x0, y0, cw, rh = 50, 430, 120, 22
    for r, row in enumerate(TABLE):
        for c, cell in enumerate(row):
            rect = pymupdf.Rect(x0 + c * cw, y0 + r * rh, x0 + (c + 1) * cw, y0 + (r + 1) * rh)
            p.draw_rect(rect, color=(0, 0, 0), width=0.8)
            p.insert_text((rect.x0 + 5, rect.y1 - 7), cell, fontsize=10)
    p.insert_text((50, 540), "Fin de la page un.", fontsize=11)

    p = doc.new_page(width=A4[0], height=A4[1])
    _edges(p)
    p.insert_text((50, 100), "Texte de la page deux.", fontsize=11)
    p.insert_image(pymupdf.Rect(50, 130, 130, 190), stream=png())

    p = doc.new_page(width=A4[0], height=A4[1])
    p.insert_image(p.rect, stream=png(60, 80, (235, 235, 230)))
    data = doc.tobytes()
    doc.close()
    return data


def plain_pdf(n: int = 3) -> bytes:
    doc = pymupdf.open()
    for k in range(n):
        doc.new_page(width=A4[0], height=A4[1]).insert_text((72, 120), f"Feuille {k + 1}", fontsize=14)
    data = doc.tobytes()
    doc.close()
    return data


def slow_pdf(n: int = 300) -> bytes:
    """``n`` pages, each with a paragraph and a ruled line: the table search reads each page
    (about 0.1 s), so the export of Markdown or HTML lasts long enough to be cancelled."""
    doc = pymupdf.open()
    for k in range(n):
        p = doc.new_page(width=A4[0], height=A4[1])
        p.insert_text((72, 120), f"Feuille {k + 1}", fontsize=14)
        p.draw_line((72, 130), (520, 130), color=(0, 0, 0), width=0.5)
    data = doc.tobytes()
    doc.close()
    return data

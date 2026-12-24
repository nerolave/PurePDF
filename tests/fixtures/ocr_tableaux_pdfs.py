"""Fix « OCR et tableaux »: a page whose letters and borders are filled outlines, as « Microsoft Print
to PDF » writes it, with a table of steps."""

from __future__ import annotations

import pymupdf

from fixtures import e05_pdfs

STEPS = [["Étape", "Action observée"],
         ["1", "Ouvrir le menu de la licence"],
         ["2", "Choisir le fichier de la licence"],
         ["3", "Cliquer sur le bouton de validation"],
         ["4", "Une fenêtre vide apparaît sans autre message"]]
XS, TOP, STEP = [60, 130, 535], 200, 28


def sheet(page, table=True):
    """The page as the printer of Windows paints it: a white ground, each border a thin filled bar."""
    page.draw_rect((40, 20, 570, 800), fill=(1, 1, 1), color=None)
    page.insert_font(fontname="F0", fontfile=e05_pdfs.ARIAL)
    page.insert_text((60, 150), "Les étapes suivantes ont été relevées dans le logiciel.", fontsize=11, fontname="F0")
    if not table:
        return
    bottom = TOP + STEP * len(STEPS)
    for n in range(len(STEPS) + 1):
        y = TOP + STEP * n
        page.draw_rect((XS[0], y, XS[-1], y + 0.6), fill=(0, 0, 0), color=None)
    for x in XS:
        page.draw_rect((x, TOP, x + 0.6, bottom), fill=(0, 0, 0), color=None)
    for n, row in enumerate(STEPS):
        for x, text in zip(XS, row):
            page.insert_text((x + 5, TOP + STEP * n + 18), text, fontsize=10, fontname="F0")


def outlined(rotation=0, table=True) -> bytes:
    with pymupdf.open() as src:
        page = src.new_page(width=595, height=842)
        sheet(page, table)
        svg = page.get_svg_image(text_as_path=True)
    with pymupdf.open("svg", svg.encode("utf-8")) as drawn:
        data = drawn.convert_to_pdf()
    doc = pymupdf.open("pdf", data)
    if rotation:  # drawn lying, shown upright by its /Rotate
        lying, up = pymupdf.open(), doc
        page = lying.new_page(width=842, height=595)
        page.show_pdf_page(page.rect, up, 0, rotate=rotation)
        page.set_rotation(rotation)
        doc = lying
    assert not doc[0].get_text().strip() and not doc[0].get_image_info()
    return e05_pdfs._save(doc)

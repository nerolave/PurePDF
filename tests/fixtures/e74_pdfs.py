"""PDF files of step 74: tables over several pages, in pictures, scanned with lines, and prose in
two columns. Text in Arial; the words are invented (no « Écrou »: the OCR drops its accent whatever the lines). ``goods`` gives the rows of every table."""

from __future__ import annotations

import pymupdf

from fixtures import e05_pdfs

COLS = [72, 182, 332, 412, 502]
HEAD = ["Référence", "Désignation", "Quantité", "Prix"]
NAMES = ["Vis inox", "Crampon", "Rondelle", "Boulon", "Joint", "Cheville", "Goujon", "Clavette", "Rivet",
         "Goupille", "Ressort", "Crochet", "Charnière", "Verrou", "Loquet", "Tirant", "Platine", "Équerre"]
STEP = 22


def goods(first: int, count: int) -> list[list[str]]:
    return [[f"A{100 + i}", NAMES[i % len(NAMES)], str(5 + 10 * i), f"{2 + 3 * i},50"]
            for i in range(first, first + count)]


def new_page(doc: pymupdf.Document) -> pymupdf.Page:
    page = doc.new_page(width=595, height=842)
    page.insert_font(fontname="F0", fontfile=e05_pdfs.ARIAL)
    page.insert_font(fontname="F1", fontfile=e05_pdfs.ARIAL.replace("arial.ttf", "arialbd.ttf"))
    return page


def write(page: pymupdf.Page, x: float, y: float, text: str, size: float = 11, font: str = "F0") -> None:
    page.insert_text((x, y), text, fontsize=size, fontname=font)


def draw(page: pymupdf.Page, rows: list, top: float = 100, cols: list | None = None, lines: bool = True,
         bold_head: bool = False, width: float = 0.8) -> None:
    cols = cols or COLS
    for r, row in enumerate(rows):
        for c, text in enumerate(row):
            y = top + r * STEP
            if lines:
                page.draw_rect(pymupdf.Rect(cols[c], y, cols[c + 1], y + STEP), width=width)
            write(page, cols[c] + 6, y + 15, text, font="F1" if bold_head and r == 0 else "F0")


def done(doc: pymupdf.Document, rotation: int = 0) -> bytes:
    """The file; with ``rotation``, the same pages drawn turned and shown upright by /Rotate."""
    if rotation:
        turned = pymupdf.open()
        for n in range(doc.page_count):
            page = turned.new_page(width=842, height=595)
            page.show_pdf_page(page.rect, doc, n, rotate=rotation)
            page.set_rotation(rotation)
        doc.close()
        doc = turned
    data = doc.tobytes(garbage=3, deflate=True)
    doc.close()
    return data


def long_table(pages: int = 3, each: int = 6, repeat: bool = True, lines: bool = True, furniture: bool = True,
               bold_head: bool = False, rotation: int = 0, title: bool = True) -> bytes:
    """One table over ``pages`` pages, ``each`` rows of goods a page, its header on every page with
    ``repeat``, the header and the footer of the document on every page with ``furniture``."""
    doc = pymupdf.open()
    for n in range(pages):
        page = new_page(doc)
        if furniture:
            write(page, 72, 40, "Société Exemple, état du stock", 9)
            write(page, 270, 815, f"Page {n + 1} sur {pages}", 9)
        rows = goods(n * each, each)
        if n == 0 or repeat:
            rows = [HEAD] + rows
        if n == 0 and title:
            write(page, 72, 84, "Détail des articles livrés en décembre.")
        draw(page, rows, 130 if n == 0 else 72, lines=lines, bold_head=bold_head)
    return done(doc, rotation)


def long_rows(pages: int = 3, each: int = 6) -> list[list[str]]:
    return [HEAD] + goods(0, pages * each)


def two_tables(kind: str) -> bytes:
    """Two tables that are not one, on two pages that follow each other:

    ``titled`` a title above the second; ``header`` another header on the same columns; ``columns``
    other columns; ``text`` a sentence under the first one."""
    doc = pymupdf.open()
    page = new_page(doc)
    draw(page, [HEAD] + goods(0, 6))
    if kind == "text":
        write(page, 72, 400, "Ce tableau est complet.")
    page = new_page(doc)
    rows, cols, top = [HEAD] + goods(6, 6), COLS, 72
    if kind == "titled":
        write(page, 72, 90, "Retours du mois", 13)
        top = 110
    elif kind == "header":
        rows[0] = ["Dossier", "Client", "Jours", "Solde"]
    elif kind == "columns":
        cols = [72, 252, 372, 432, 502]
    draw(page, rows, top, cols)
    return done(doc)


def picture(rows: list, lines: bool = True, dpi: int = 200, width: float = 1.0) -> pymupdf.Pixmap:
    """The table alone, as a picture cut around it."""
    doc = pymupdf.open()
    page = new_page(doc)
    draw(page, rows, 100, lines=lines, width=width)
    clip = pymupdf.Rect(COLS[0] - 4, 96, COLS[-1] + 4, 104 + STEP * len(rows))
    pix = page.get_pixmap(dpi=dpi, colorspace=pymupdf.csGRAY, alpha=False, clip=clip)
    doc.close()
    return pix


def picture_in_text(lines: bool = True, rotation: int = 0, rows: list | None = None) -> bytes:
    """A page of text that shows a table as a picture, its top left corner at (68, 196)."""
    rows = rows or [HEAD] + goods(0, 8)
    doc = pymupdf.open()
    page = new_page(doc)
    for i in range(4):
        write(page, 72, 90 + 18 * i, "Les articles reçus cette semaine figurent dans le relevé ci-dessous.")
    pix = picture(rows, lines)
    page.insert_image(pymupdf.Rect(68, 196, 68 + pix.width * 72 / 200, 196 + pix.height * 72 / 200), pixmap=pix)
    for i in range(3):
        write(page, 72, 500 + 18 * i, "Le magasin confirme la réception de chaque article sous huit jours.")
    return done(doc, rotation)


def scan(rows: list | None = None, pages: int = 1, width: float = 1.0) -> bytes:
    """Pages that are a picture only: a table with lines."""
    rows = rows or [HEAD] + goods(0, 8)
    src = pymupdf.open()
    page = new_page(src)
    draw(page, rows, 100, width=width)
    pix = page.get_pixmap(dpi=200, colorspace=pymupdf.csGRAY, alpha=False)
    src.close()
    doc = pymupdf.open()
    for _ in range(pages):
        scanned = doc.new_page(width=595, height=842)
        scanned.insert_image(scanned.rect, pixmap=pix)
    return done(doc)


PROSE = ("Le conseil a examiné les comptes de la saison et les a approuvés sans réserve. Les travaux de la "
         "salle commencent en mars et durent trois mois. Chaque adhérent reçoit une lettre qui dit les dates, "
         "les horaires et le nom du responsable. La prochaine réunion se tient à la mairie, un jeudi soir. ") * 4


def prose() -> bytes:
    """Two columns of prose, as a newsletter."""
    doc = pymupdf.open()
    page = new_page(doc)
    write(page, 72, 70, "Lettre de l'association", 16, "F1")
    for x in (72, 310):
        page.insert_textbox(pymupdf.Rect(x, 100, x + 214, 760), PROSE, fontsize=11, fontname="F0")
    return done(doc)

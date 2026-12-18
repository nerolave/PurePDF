"""Step 41, the scans whose reads the selection keeps (tests/test_e41_*.py).

Each page is an image only (no text), as a scanner gives it: lines of text and a table drawn
with lines, rendered in grey. The pages differ by their words unless asked otherwise.
"""

from __future__ import annotations

import pymupdf

LINES = [["Facture numéro {n} du client", "Montant réglé par virement"],
         ["Relevé {n} des comptes", "Solde reporté au mois suivant"],
         ["Courrier {n} de la mairie", "Demande de pièces justificatives"],
         ["Contrat {n} de location", "Loyer payable le premier du mois"],
         ["Bulletin {n} de paie", "Net à payer avant impôt"],
         ["Attestation {n} sur l'honneur", "Fait pour servir et valoir"],
         ["Devis {n} des travaux", "Validité de trente jours"],
         ["Avis {n} d'imposition", "Revenu fiscal de référence"]]
TABLE = [["Nom", "Ville", "Total"], ["Martin", "Paris", "120"], ["Durand", "Lyon", "340"]]


def _scan_image(lines: list[str], size: tuple[float, float], dpi: int, table: bool) -> pymupdf.Pixmap:
    src = pymupdf.open()
    page = src.new_page(width=size[0], height=size[1])
    scale = size[0] / 595
    for i, line in enumerate(lines):
        page.insert_text((40 * scale, (60 + 26 * i) * scale), line, fontsize=16 * scale, fontname="helv")
    if table:
        cols = [40 * scale + c * 150 * scale for c in range(4)]
        for r, row in enumerate(TABLE):
            for c, text in enumerate(row):
                top = (150 + r * 32) * scale
                page.draw_rect(pymupdf.Rect(cols[c], top, cols[c + 1], top + 32 * scale), width=1.2 * scale)
                page.insert_text((cols[c] + 8 * scale, top + 22 * scale), text, fontsize=15 * scale,
                                 fontname="helv")
    pix = page.get_pixmap(dpi=dpi, colorspace=pymupdf.csGRAY, alpha=False)
    src.close()
    return pix


def scan_pdf(pages: int = 6, size: tuple[float, float] = (595, 842), dpi: int = 72,
             lines: list[list[str]] | None = None, table: bool = True) -> bytes:
    """``pages`` scanned pages of distinct images (page n shows LINES[n % 8] with its number n),
    or the pages of ``lines`` when given; a table with lines on each page when ``table``."""
    texts = lines or [[t.format(n=n + 1) for t in LINES[n % len(LINES)]] for n in range(pages)]
    doc = pymupdf.open()
    for text in texts:
        page = doc.new_page(width=size[0], height=size[1])
        page.insert_image(page.rect, pixmap=_scan_image(text, size, dpi, table))
    data = doc.tobytes(garbage=3, deflate=True)
    doc.close()
    return data


def one_word_apart_pdf() -> bytes:
    """Two scanned pages that differ by one word only."""
    return scan_pdf(lines=[["Le dossier est accepté", "Signé le lundi"],
                           ["Le dossier est refusé", "Signé le lundi"]])


def blank_pdf() -> bytes:
    doc = pymupdf.open()
    doc.new_page(width=595, height=842)
    data = doc.tobytes()
    doc.close()
    return data

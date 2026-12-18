"""Step 49, the documents of the search (tests/test_e49_*.py, tests/e2e/test_e49_*.py).

Made by PyMuPDF, never from echantillons/:

* ``mixed()``: page 1 words with accents and cases of every kind, a word cut by a hyphen at the
  end of a line and a compound word inside a line; page 2 turned by 90 degrees; page 3 a scan
  made searchable (an image and its invisible text, render_mode 3, as the OCR of step 05 writes
  it); pages 4 and 5 without any text (a drawn frame only, no image: nothing for an OCR).
* ``long_doc(pages)``: pages of text, the word « aiguille » on the pages of ``NEEDLE_PAGES``.
"""

from __future__ import annotations

import pymupdf

PAGE_1 = [
    "Le Résumé du DOCUMENT annuel",
    "Une élève et un ELEVE lisent le résumé.",
    "Le café est servi au Café des arts.",
    "Ceci est un passage du docu-",
    "ment important et du porte-monnaie.",
]
PAGE_2 = ["Une page tournée porte la girafe unique."]
SCAN_WORDS = "Facture scannée numéro douze"
NEEDLE_PAGES = (7, 150, 299)


def _text_page(doc: pymupdf.Document, lines: list[str], rotation: int = 0) -> None:
    page = doc.new_page(width=595, height=842)
    for i, line in enumerate(lines):
        page.insert_text((60, 90 + 28 * i), line, fontsize=14, fontname="helv")
    if rotation:
        page.set_rotation(rotation)


def _scan_page(doc: pymupdf.Document) -> None:
    src = pymupdf.open()
    sp = src.new_page(width=595, height=842)
    sp.insert_text((60, 120), SCAN_WORDS, fontsize=18, fontname="helv")
    pix = sp.get_pixmap(dpi=100, colorspace=pymupdf.csGRAY, alpha=False)
    src.close()
    page = doc.new_page(width=595, height=842)
    page.insert_image(page.rect, pixmap=pix)
    page.insert_text((60, 120), SCAN_WORDS, fontsize=18, fontname="helv", render_mode=3)


def _empty_page(doc: pymupdf.Document) -> None:
    page = doc.new_page(width=595, height=842)
    page.draw_rect(pymupdf.Rect(60, 60, 535, 782), width=1)


def mixed() -> bytes:
    doc = pymupdf.open()
    _text_page(doc, PAGE_1)
    _text_page(doc, PAGE_2, rotation=90)
    _scan_page(doc)
    _empty_page(doc)
    _empty_page(doc)
    data = doc.tobytes()
    doc.close()
    return data


def long_doc(pages: int = 300) -> bytes:
    doc = pymupdf.open()
    for n in range(pages):
        lines = [f"Page {n + 1} du long rapport annuel, chapitre {n // 10 + 1}."]
        lines += [f"Ligne {k} de texte ordinaire pour remplir la page {n + 1} sans rien de rare."
                  for k in range(1, 31)]
        if n in NEEDLE_PAGES:
            lines[12] = "Ici se cache une aiguille dans la botte de foin."
        page = doc.new_page(width=595, height=842)
        for i, line in enumerate(lines):
            page.insert_text((50, 60 + 24 * i), line, fontsize=11, fontname="helv")
    data = doc.tobytes()
    doc.close()
    return data

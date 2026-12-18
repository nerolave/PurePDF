"""PDF files of the step 05 tests (scans, OCR), built by PyMuPDF.

A scan is text drawn with Arial of C:\\Windows\\Fonts on a small page (300 x 200
points), rendered to an image at 250 dpi, then put alone on a new page: the page
has no extractable text, only the image. Nothing is downloaded.

``CASES`` lists, for each scan of point 1 of the recipe, the builder, the word to
correct and its page. ``tessdata_dir()`` finds the OCR languages.
"""

from __future__ import annotations

import os
from pathlib import Path

import numpy as np
import pymupdf

ARIAL = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts", "arial.ttf")
WIDTH, HEIGHT = 300, 200
DPI = 250
BEIGE = (0.93, 0.89, 0.78)
INK_BLUE = (0.1, 0.15, 0.45)

FRENCH = ["Facture numéro 2026", "Montant réglé hier"]
ENGLISH = ["Invoice paid today"]


def tessdata_dir() -> Path | None:
    """The first folder ``tessdata`` holding fra and eng found above ``tests/``."""
    here = Path(__file__).resolve().parents[1]
    for folder in [here, *here.parents]:
        cand = folder / "tessdata"
        if (cand / "fra.traineddata").is_file() and (cand / "eng.traineddata").is_file():
            return cand
    return None


def _save(doc: pymupdf.Document) -> bytes:
    data = doc.tobytes(garbage=3, deflate=True)
    doc.close()
    return data


def _drawn(lines: list, background=(1, 1, 1), ink=(0, 0, 0), gray=True,
           size: float = 16) -> pymupdf.Pixmap:
    """``lines`` written on a page of WIDTH x HEIGHT, rendered at DPI."""
    doc = pymupdf.open()
    page = doc.new_page(width=WIDTH, height=HEIGHT)
    if background != (1, 1, 1):
        page.draw_rect(page.rect, color=None, fill=background)
    page.insert_font(fontname="F0", fontfile=ARIAL)
    y = 50
    for text in lines:
        page.insert_text((24, y), text, fontsize=size, fontname="F0", color=ink)
        y += 40
    pix = page.get_pixmap(dpi=DPI, colorspace=pymupdf.csGRAY if gray else pymupdf.csRGB,
                          alpha=False)
    doc.close()
    return pix


def _scan_page(doc: pymupdf.Document, image: bytes, width=WIDTH, height=HEIGHT) -> pymupdf.Page:
    page = doc.new_page(width=width, height=height)
    page.insert_image(page.rect, stream=image)
    return page


def gray_png_pdf() -> bytes:
    """Grey scan (PNG): French words with accents and English words."""
    doc = pymupdf.open()
    _scan_page(doc, _drawn(FRENCH + ENGLISH).tobytes("png"))
    return _save(doc)


def beige_jpeg_pdf() -> bytes:
    """Colour scan encoded in JPEG, dark blue ink on beige paper."""
    doc = pymupdf.open()
    pix = _drawn(["Devis numéro 4512", "Livraison prévue lundi"], background=BEIGE,
                 ink=INK_BLUE, gray=False)
    _scan_page(doc, pix.tobytes("jpeg", jpg_quality=92))
    return _save(doc)


def repeated_pdf() -> bytes:
    """The same word twice on the page."""
    doc = pymupdf.open()
    _scan_page(doc, _drawn(["Total hors taxes", "Remise sur Total"]).tobytes("png"))
    return _save(doc)


def two_pages_pdf() -> bytes:
    """A scan of two pages."""
    doc = pymupdf.open()
    _scan_page(doc, _drawn(["Première page lue", "Contrat signé"]).tobytes("png"))
    _scan_page(doc, _drawn(["Seconde page lue", "Annexe jointe"]).tobytes("png"))
    return _save(doc)


def rotated_pdf() -> bytes:
    """The image lies on its side in the page, /Rotate 90 shows it upright."""
    pix = _drawn(["Bordereau tourné", "Colis expédié"])
    arr = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width)
    lying = np.ascontiguousarray(np.rot90(arr, k=1))  # counterclockwise
    turned = pymupdf.Pixmap(pymupdf.csGRAY, lying.shape[1], lying.shape[0], lying.tobytes(), 0)
    doc = pymupdf.open()
    page = _scan_page(doc, turned.tobytes("png"), width=HEIGHT, height=WIDTH)
    page.set_rotation(90)
    return _save(doc)


def one_bit_pdf() -> bytes:
    """A scan whose image has one bit per pixel (DeviceGray, BitsPerComponent 1)."""
    pix = _drawn(["Reçu numéro 77", "Payé comptant"])
    arr = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width)
    bits = np.packbits(arr >= 128, axis=1)  # 1 = white with DeviceGray
    doc = pymupdf.open()
    page = _scan_page(doc, pix.tobytes("png"))
    xref = page.get_images()[0][0]
    doc.update_object(xref, (
        f"<< /Type /XObject /Subtype /Image /Width {pix.width} /Height {pix.height} "
        f"/ColorSpace /DeviceGray /BitsPerComponent 1 >>"))
    doc.update_stream(xref, bits.tobytes())  # compressed by PyMuPDF
    return _save(doc)


def software_pdf() -> bytes:
    """A page of a program: real text, no image."""
    doc = pymupdf.open()
    page = doc.new_page(width=WIDTH, height=HEIGHT)
    page.insert_text((24, 50), "Texte déjà présent", fontsize=14, fontname="helv")
    return _save(doc)


def blank_pdf() -> bytes:
    """An empty page, without image."""
    doc = pymupdf.open()
    doc.new_page(width=WIDTH, height=HEIGHT)
    return _save(doc)


def mixed_pdf() -> bytes:
    """A scan, a page of a program and an empty page: one page only to recognise."""
    doc = pymupdf.open("pdf", gray_png_pdf())
    for extra in (software_pdf(), blank_pdf()):
        other = pymupdf.open("pdf", extra)
        doc.insert_pdf(other)
        other.close()
    return _save(doc)


MIXED_LINE = "Ligne ajoutée hors image"


def mixed_page_pdf() -> bytes:
    """A page of 300 x 260 points: the grey scan on its top 200 points, nothing below.

    Recognise it, then give it to ``with_software_line``: the page then holds the
    recognised words on the image and a line of a program under it."""
    doc = pymupdf.open()
    page = doc.new_page(width=WIDTH, height=HEIGHT + 60)
    page.insert_image(pymupdf.Rect(0, 0, WIDTH, HEIGHT), stream=_drawn(FRENCH + ENGLISH).tobytes("png"))
    return _save(doc)


def with_software_line(data: bytes) -> bytes:
    """``data`` with MIXED_LINE written in Arial (visible, embedded) under the image of page 1."""
    doc = pymupdf.open("pdf", data)
    page = doc[0]
    page.insert_font(fontname="F9", fontfile=ARIAL)
    page.insert_text((24, HEIGHT + 35), MIXED_LINE, fontsize=14, fontname="F9")
    return _save(doc)


# name -> (builder, word to correct, its page); every case is a scan.
CASES = {
    "gray_png": (gray_png_pdf, "numéro", 0),
    "beige_jpeg": (beige_jpeg_pdf, "prévue", 0),
    "repeated": (repeated_pdf, "Total", 0),
    "two_pages": (two_pages_pdf, "Annexe", 1),
    "rotated": (rotated_pdf, "tourné", 0),
    "one_bit": (one_bit_pdf, "comptant", 0),
}

# Words each scan must read back after the OCR (point 5).
EXPECTED = {
    "gray_png": ["Facture", "numéro", "2026", "Montant", "réglé", "hier", "Invoice", "paid", "today"],
    "beige_jpeg": ["Devis", "numéro", "4512", "Livraison", "prévue", "lundi"],
    "repeated": ["Total", "hors", "taxes", "Remise", "sur", "Total"],
    "two_pages": ["Première", "Contrat", "signé", "Seconde", "Annexe", "jointe"],
    "rotated": ["Bordereau", "tourné", "Colis", "expédié"],
    "one_bit": ["Reçu", "numéro", "77", "Payé", "comptant"],
}

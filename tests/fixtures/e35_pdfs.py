"""PDF files of the step 35 tests: scans whose true text and line places are known.

Each scan is a page written by PyMuPDF with a font of C:\\Windows\\Fonts, rendered to an
image (grey, or colour for the invoice and its photo) and put alone on a new page of the
same size: the page has no text, only the image. ``Scan.lines`` keeps, for each line
written, its text and the point where its baseline starts on the displayed page (the
image fills the page, so a point of the written page is the same point of the scan). The
tilted scan is written turned by 1 degree around the centre of the page, its points
turned with it. Nothing is downloaded.

``CORPUS`` names the builders of point 7 of the recipe; ``synth_scans(dpi)`` turns the
PDF files of the human (``echantillons/exemples-word/document-*.pdf``, ignored by git)
into scans at ``dpi``, with their true text, or yields nothing when they are absent.
"""

from __future__ import annotations

import glob
import math
import os
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pymupdf

FONTS = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
A4 = (595.0, 842.0)
PAPER = (0.97, 0.96, 0.93)


@dataclass
class Scan:
    name: str
    data: bytes
    lines: list = field(default_factory=list)  # (text, (x, y) of the start of the baseline)
    dpi: int = 300
    boxes: list = field(default_factory=list)  # the true box of each word written (invoice)

    @property
    def words(self) -> list:
        return [w for text, _p in self.lines for w in text.split()]


LETTER = [
    "Société Martin et Fils",
    "12 rue des Lilas, 69003 Lyon",
    "",
    "Lyon, le 4 février 2026",
    "",
    "Madame, Monsieur,",
    "",
    "Je vous confirme par la présente notre rendez-vous du mardi",
    "douze janvier à quatorze heures, dans nos bureaux de la rue",
    "des Lilas. Nous examinerons ensemble le devis numéro 4512",
    "ainsi que les conditions de livraison des fournitures",
    "commandées en décembre dernier pour votre atelier.",
    "",
    "Je reste à votre disposition pour tout renseignement",
    "complémentaire et vous prie de recevoir mes salutations.",
    "",
    "Pierre Martin",
]

COLUMN_TEXT = (
    "Le conseil municipal s'est réuni jeudi soir pour examiner le budget de la commune. "
    "Les travaux de la place du marché commenceront au printemps et dureront six mois. "
    "Les riverains seront informés par courrier des déviations prévues pendant le chantier. "
    "La bibliothèque ouvrira désormais le samedi matin, à la demande des familles. "
    "Une réunion publique aura lieu le quinze mars à la salle des fêtes. "
    "Chacun pourra y poser ses questions sur les projets de l'année."
)


def _font(page: pymupdf.Page, name: str, file: str) -> str:
    page.insert_font(fontname=name, fontfile=os.path.join(FONTS, file))
    return name


def _turn(point, angle: float, centre) -> tuple:
    """``point`` turned by ``angle`` degrees (counter clockwise on the screen) round ``centre``."""
    a = math.radians(angle)
    x, y = point[0] - centre[0], point[1] - centre[1]
    return (centre[0] + x * math.cos(a) + y * math.sin(a), centre[1] - x * math.sin(a) + y * math.cos(a))


def _write(page, lines: list, font: str, size: float, x: float, y: float, step: float,
           angle: float = 0.0, bold_lines=(), bold_font: str | None = None, color=(0, 0, 0)) -> list:
    out = []
    centre = (page.rect.width / 2, page.rect.height / 2)
    for n, text in enumerate(lines):
        if text:
            name = bold_font if (n in bold_lines and bold_font) else font
            start = (x, y)
            if angle:
                start = _turn(start, angle, centre)
                page.insert_text(start, text, fontsize=size, fontname=name, color=color,
                                 morph=(pymupdf.Point(start), pymupdf.Matrix(1, 1).prerotate(-angle)))
            else:
                page.insert_text(start, text, fontsize=size, fontname=name, color=color)
            out.append((text, start))
        y += step
    return out


def _scan(src: pymupdf.Document, dpi: int, gray: bool = True) -> bytes:
    """Every page of ``src`` rendered at ``dpi`` and put alone on a page of its size."""
    out = pymupdf.open()
    for page in src:
        pix = page.get_pixmap(dpi=dpi, colorspace=pymupdf.csGRAY if gray else pymupdf.csRGB, alpha=False)
        new = out.new_page(width=page.rect.width, height=page.rect.height)
        new.insert_image(new.rect, pixmap=pix)
    data = out.tobytes(garbage=3, deflate=True)
    out.close()
    return data


def _paper(page) -> None:
    page.draw_rect(page.rect, color=None, fill=PAPER)


def letter(dpi: int = 300, angle: float = 0.0) -> Scan:
    """A typewritten letter (Courier New 11 points) on cream paper."""
    src = pymupdf.open()
    page = src.new_page(width=A4[0], height=A4[1])
    _paper(page)
    f = _font(page, "F0", "cour.ttf")
    lines = _write(page, LETTER, f, 11, 72, 110, 17, angle=angle)
    data = _scan(src, dpi)
    name = f"lettre_{dpi}" + (f"_penchee_{angle:g}" if angle else "")
    return Scan(name, data, lines, dpi)


def _photo(width: int, height: int) -> pymupdf.Pixmap:
    """A colour picture made of smooth waves and grain: no plain paper anywhere."""
    rng = np.random.default_rng(35)
    y, x = np.mgrid[0:height, 0:width]
    r = 128 + 90 * np.sin(x / 17.0) * np.cos(y / 23.0)
    g = 128 + 90 * np.sin((x + y) / 29.0)
    b = 128 + 90 * np.cos(x / 11.0 - y / 31.0)
    arr = np.stack([r, g, b], axis=2) + rng.normal(0, 18, (height, width, 3))
    arr = np.clip(arr, 0, 255).astype(np.uint8)
    return pymupdf.Pixmap(pymupdf.csRGB, width, height, arr.tobytes(), False)


INVOICE_HEAD = ["FACTURE N° 2026-0412", "Atelier Dubois, 8 avenue Foch, 75016 Paris"]
INVOICE_ROWS = [
    ("Désignation", "Quantité", "Prix", "Total"),
    ("Chaises en chêne", "4", "120,00", "480,00"),
    ("Table ronde", "1", "650,00", "650,00"),
    ("Livraison", "1", "45,00", "45,00"),
]
INVOICE_FOOT = ["Total à payer : 1175,00 euros", "Paiement à trente jours."]


def invoice(dpi: int = 300) -> Scan:
    """An invoice: a photo, a table with its rules, a bold title, Arial 11 points."""
    src = pymupdf.open()
    page = src.new_page(width=A4[0], height=A4[1])
    regular = _font(page, "F0", "arial.ttf")
    bold = _font(page, "F1", "arialbd.ttf")
    page.insert_image(pymupdf.Rect(400, 60, 530, 150), pixmap=_photo(260, 180))
    lines = _write(page, INVOICE_HEAD, regular, 12, 60, 90, 22, bold_lines=(0,), bold_font=bold)
    cols = (60, 260, 360, 450)
    y = 220
    for n, row in enumerate(INVOICE_ROWS):
        for x, cell in zip(cols, row):
            page.insert_text((x + 6, y), cell, fontsize=11, fontname=bold if n == 0 else regular)
            lines.append((cell, (x + 6, y)))
        y += 24
    top, bottom = 220 - 16, 220 - 16 + 24 * len(INVOICE_ROWS)
    for k in range(len(INVOICE_ROWS) + 1):
        page.draw_line((60, top + 24 * k), (540, top + 24 * k), color=(0, 0, 0), width=0.8)
    for x in cols + (540,):
        page.draw_line((x, top), (x, bottom), color=(0, 0, 0), width=0.8)
    lines += _write(page, INVOICE_FOOT, regular, 11, 60, bottom + 40, 20)
    boxes = [pymupdf.Rect(w[:4]) for w in src[0].get_text("words")]
    data = _scan(src, dpi, gray=False)
    return Scan(f"facture_{dpi}", data, lines, dpi, boxes)


def _wrap(text: str, plan: pymupdf.Font, size: float, width: float) -> list:
    out, current = [], ""
    for word in text.split():
        cand = (current + " " + word).strip()
        if plan.text_length(cand, fontsize=size) > width and current:
            out.append(current)
            current = word
        else:
            current = cand
    if current:
        out.append(current)
    return out


def two_columns(dpi: int = 300) -> Scan:
    """Two columns of Times New Roman 11 points under a title across both."""
    src = pymupdf.open()
    page = src.new_page(width=A4[0], height=A4[1])
    f = _font(page, "F0", "times.ttf")
    fb = _font(page, "F1", "timesbd.ttf")
    lines = _write(page, ["La vie de la commune"], fb, 16, 60, 80, 20)
    font = pymupdf.Font(fontfile=os.path.join(FONTS, "times.ttf"))
    sentences = COLUMN_TEXT.split(". ")
    left = ". ".join(sentences[:3]) + "."
    right = ". ".join(sentences[3:])
    for x, text in ((60, left), (315, right)):
        lines += _write(page, _wrap(text, font, 11, 220), f, 11, x, 130, 15)
    data = _scan(src, dpi)
    return Scan(f"deux_colonnes_{dpi}", data, lines, dpi)


CORPUS = {
    "lettre_300": lambda: letter(300),
    "facture_300": lambda: invoice(300),
    "deux_colonnes_300": lambda: two_columns(300),
    "lettre_150": lambda: letter(150),
    "lettre_penchee_1": lambda: letter(300, angle=1.0),
}


def samples_folder() -> Path | None:
    """``echantillons/exemples-word`` of the main repository (above the worktree), if there."""
    here = Path(__file__).resolve().parents[1]
    for folder in [here, *here.parents]:
        cand = folder / "echantillons" / "exemples-word"
        if cand.is_dir() and glob.glob(str(cand / "document-*.pdf")):
            return cand
    return None


def samples() -> list:
    """Paths of the PDF files of the human (Word PDF files, not scans)."""
    folder = samples_folder()
    return sorted(glob.glob(str(folder / "document-*.pdf"))) if folder else []


def synth_scans(dpi: int, first_pages: int = 1) -> list:
    """(name, scan bytes, true words of each page) of the first pages of each sample."""
    out = []
    for path in samples():
        src = pymupdf.open(path)
        keep = pymupdf.open()
        keep.insert_pdf(src, to_page=min(first_pages, src.page_count) - 1)
        truth = [[w[4] for w in p.get_text("words", sort=True)] for p in keep]
        out.append((f"{Path(path).stem}_{dpi}", _scan(keep, dpi, gray=False), truth))
        src.close()
    return out

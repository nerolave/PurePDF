"""PDF of the step 24 tests (the format painter), built by PyMuPDF.

Two pages whose fonts differ, both pages calling their first font ``F1`` (so that a
font object taken from the other page must be written under a name of its own):

* page 1 (index 0), Times New Roman of C:\\Windows\\Fonts (regular ``F1``, bold ``F2``,
  italic ``F3``), aligned left, line step 1.2 sizes. Block ``SOURCE``: a paragraph whose
  passages are regular, bold red 14 points (``Important``), italic (``penché``), and blue
  (``bleu``). Block ``OTHER``: a plain paragraph lower on the page, with the words
  ``d'aujourd'hui`` and ``porte-plume``.
* page 2 (index 1), Arial (``F1``), centred, line step 1.6 sizes. Block ``TARGET``: a
  plain paragraph of three lines; block ``TARGET2``: a plain paragraph lower.

Nothing is downloaded; every line is written by ``insert_text`` as in step 07.
"""

from __future__ import annotations

import os

import pymupdf

FONTS = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
TIMES = os.path.join(FONTS, "times.ttf")
TIMES_BOLD = os.path.join(FONTS, "timesbd.ttf")
TIMES_ITALIC = os.path.join(FONTS, "timesi.ttf")
ARIAL = os.path.join(FONTS, "arial.ttf")

BODY = 11.0
BIG = 14.0
RED = (0.8, 0.1, 0.1)
BLUE = (0.1, 0.2, 0.7)
WIDTH, HEIGHT = 595, 842
X0 = 72

SOURCE = [  # one line: (text, resource, size, colour)
    ("Une phrase avec un mot ", "F1", BODY, (0, 0, 0)),
    ("Important", "F2", BIG, RED),
    (" puis un mot ", "F1", BODY, (0, 0, 0)),
    ("penché", "F3", BODY, (0, 0, 0)),
    (" et un mot ", "F1", BODY, (0, 0, 0)),
    ("bleu", "F1", BODY, BLUE),
    (" sur la page.", "F1", BODY, (0, 0, 0)),
]
OTHER = ["Un autre paragraphe d'aujourd'hui, écrit au porte-plume", "sans aucune mise en forme particulière."]
TARGET = ["Le paragraphe cible de la page deux reçoit", "la mise en forme copiée sur la page un,", "mot par mot."]
TARGET2 = ["Un second bloc de la page deux, plus bas,", "pour un pinceau gardé."]

_FILES = {"F1": TIMES, "F2": TIMES_BOLD, "F3": TIMES_ITALIC}


def _metrics(path: str) -> pymupdf.Font:
    return pymupdf.Font(fontfile=path)


def build() -> bytes:
    doc = pymupdf.open()
    one = doc.new_page(width=WIDTH, height=HEIGHT)
    for name, path in _FILES.items():
        one.insert_font(fontname=name, fontfile=path)
    x, y = X0, 120.0
    for text, key, size, color in SOURCE:
        one.insert_text((x, y), text, fontsize=size, fontname=key, color=color)
        x += _metrics(_FILES[key]).text_length(text, fontsize=size)
    y = 240.0
    for line in OTHER:
        one.insert_text((X0, y), line, fontsize=BODY, fontname="F1")
        y += 1.2 * BODY

    _page_two(doc)
    data = doc.tobytes(garbage=3, deflate=True)
    doc.close()
    return data


def _page_two(doc: pymupdf.Document) -> None:
    two = doc.new_page(width=WIDTH, height=HEIGHT)
    two.insert_font(fontname="F1", fontfile=ARIAL)
    arial = _metrics(ARIAL)
    for top, lines in ((120.0, TARGET), (300.0, TARGET2)):
        y = top
        for line in lines:
            w = arial.text_length(line, fontsize=BODY)
            two.insert_text(((WIDTH - w) / 2, y), line, fontsize=BODY, fontname="F1")
            y += 1.6 * BODY


SUBSET_TEXT = "cible bel"


def subset_document() -> bytes:
    """Page 1 writes only ``SUBSET_TEXT`` in Times New Roman, page 2 is the page 2 of
    ``build()``; every font is then reduced to the letters its page writes
    (``subset_fonts``), so the Times of page 1 draws ``c i b l e`` and the space only."""
    doc = pymupdf.open()
    one = doc.new_page(width=WIDTH, height=HEIGHT)
    one.insert_font(fontname="F1", fontfile=TIMES)
    one.insert_text((X0, 120.0), SUBSET_TEXT, fontsize=BODY, fontname="F1")
    _page_two(doc)
    doc.subset_fonts()
    data = doc.tobytes(garbage=3, deflate=True)
    doc.close()
    return data


def other_document() -> bytes:
    """A one page PDF in Courier New only: its font is in no page of ``build()``."""
    doc = pymupdf.open()
    page = doc.new_page(width=WIDTH, height=HEIGHT)
    page.insert_font(fontname="F1", fontfile=os.path.join(FONTS, "cour.ttf"))
    page.insert_text((X0, 120), "Un texte en Courier New.", fontsize=BODY, fontname="F1")
    data = doc.tobytes(garbage=3, deflate=True)
    doc.close()
    return data

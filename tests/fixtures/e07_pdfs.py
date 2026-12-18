"""PDF files of the step 07 tests (editing text as in a word processor), built by PyMuPDF.

Every line is written by ``insert_text``, piece after piece, as a program that
exports to PDF does (never by ``insert_htmlbox``, which the engine does not use
either). Fonts: Times New Roman and Arial of C:\\Windows\\Fonts, Helvetica of the
Base 14; nothing is downloaded.

``CASES`` maps a name to ``{"build", "page", "blocks"}``: ``blocks`` lists, in reading
order, the ``(type, text)`` the analysis must give (text after normalisation of the
spaces, ligatures unfolded). ``MIXED`` gives the styled passages of the mixed
paragraph of the report.
"""

from __future__ import annotations

import os

import pymupdf

FONTS = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
TIMES = os.path.join(FONTS, "times.ttf")
TIMES_BOLD = os.path.join(FONTS, "timesbd.ttf")
TIMES_ITALIC = os.path.join(FONTS, "timesi.ttf")
ARIAL = os.path.join(FONTS, "arial.ttf")
ARIAL_BOLD = os.path.join(FONTS, "arialbd.ttf")

BLUE = (0.1, 0.2, 0.6)
RED = (0.8, 0.1, 0.1)
BODY = 11.0
STEP = 1.2  # line spacing of the body paragraphs, in sizes
WIDTH, HEIGHT = 595, 842

_FILES = {"T": TIMES, "TB": TIMES_BOLD, "TI": TIMES_ITALIC, "A": ARIAL, "AB": ARIAL_BOLD}
_METRICS: dict = {}


def _font(key: str) -> pymupdf.Font:
    if key not in _METRICS:
        _METRICS[key] = pymupdf.Font(fontfile=_FILES[key])
    return _METRICS[key]


def _save(doc: pymupdf.Document) -> bytes:
    data = doc.tobytes(garbage=3, deflate=True)
    doc.close()
    return data


def _install(page: pymupdf.Page, *keys: str) -> None:
    for key in keys:
        page.insert_font(fontname="F" + key, fontfile=_FILES[key])


def width(pieces: list, size: float) -> float:
    return sum(_font(k).text_length(t, fontsize=size) for t, k, _c in pieces)


def _pieces(page: pymupdf.Page, x: float, y: float, pieces: list, size: float, **kw) -> None:
    """Write ``pieces`` [(text, font key, colour)] one after the other on the baseline y."""
    for text, key, color in pieces:
        page.insert_text((x, y), text, fontsize=size, fontname="F" + key, color=color, **kw)
        x += _font(key).text_length(text, fontsize=size)


def _paragraph(page, x, y, width_, lines, size, step, align="gauche", key="T", color=(0, 0, 0)):
    """Lines of one style, aligned in ``x .. x + width_``; returns the baseline after the last."""
    for i, text in enumerate(lines):
        w = _font(key).text_length(text, fontsize=size)
        if align == "justifie" and i < len(lines) - 1:
            words = text.split(" ")
            gap = (width_ - sum(_font(key).text_length(t, fontsize=size) for t in words)) / (len(words) - 1)
            wx = x
            for word in words:
                page.insert_text((wx, y), word, fontsize=size, fontname="F" + key, color=color)
                wx += _font(key).text_length(word, fontsize=size) + gap
        else:
            dx = {"centre": (width_ - w) / 2, "droite": width_ - w}.get(align, 0.0)
            page.insert_text((x + dx, y), text, fontsize=size, fontname="F" + key, color=color)
        y += step * size
    return y


# ---- the report -------------------------------------------------------------------

TITLE1 = "Rapport annuel"
TITLE2 = "Résultats de l'exercice"
PARA1 = ["Cette année a vu une croissance régulière des ventes dans",
         "toutes les régions, portée par une organisation plus efficace",
         "et par des équipes que la direction remercie ici."]
MIXED = [("Ce paragraphe mêle ", "T", (0, 0, 0)), ("un passage gras", "TB", (0, 0, 0)),
         (", un ", "T", (0, 0, 0)), ("passage italique", "TI", (0, 0, 0)),
         (" et un ", "T", (0, 0, 0)), ("passage rouge", "T", RED), (".", "T", (0, 0, 0))]
PARA2_REST = ["Les autres lignes de ce paragraphe sont écrites en romain",
              "ordinaire, sans aucune mise en forme particulière."]
LIST = ["• Premier élément de la liste", "• Deuxième élément de la liste", "• Troisième élément de la liste"]
PARA3 = ["Ce troisième paragraphe est encadré par une image au-dessus",
         "et par un trait horizontal au-dessous, qui ne le touchent pas,",
         "afin de vérifier que le moteur ne les abîme jamais."]

X0 = 72.0
REPORT = {}  # name -> baseline of the first line, filled by report_pdf


def _image() -> bytes:
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 40, 20), False)
    pix.set_rect(pix.irect, (40, 120, 200))
    return pix.tobytes("png")


def report_pdf() -> bytes:
    doc = pymupdf.open()
    page = doc.new_page(width=WIDTH, height=HEIGHT)
    _install(page, "T", "TB", "TI", "AB")
    y = 90.0
    REPORT["title1"] = y
    _pieces(page, X0, y, [(TITLE1, "AB", BLUE)], 24)
    y += 40
    REPORT["title2"] = y
    _pieces(page, X0, y, [(TITLE2, "AB", (0, 0, 0))], 16)
    y += 30
    REPORT["para1"] = y
    y = _paragraph(page, X0, y, 0, PARA1, BODY, STEP) + 1.5 * BODY
    REPORT["mixed"] = y
    _pieces(page, X0, y, MIXED, BODY)
    y = _paragraph(page, X0, y + STEP * BODY, 0, PARA2_REST, BODY, STEP) + 1.5 * BODY
    REPORT["list"] = y
    for item in LIST:
        page.insert_text((X0, y), item, fontsize=BODY, fontname="FT")
        y += 2 * BODY
    y += 1.5 * BODY
    # Image 4 pt above the first line of the third paragraph, a rule 4 pt under its last.
    top = y - 0.9 * BODY - 4
    page.insert_image(pymupdf.Rect(X0, top - 20, X0 + 40, top), stream=_image())
    REPORT["para3"] = y
    y = _paragraph(page, X0, y, 0, PARA3, BODY, STEP)
    bottom = y - STEP * BODY + 0.25 * BODY + 4
    page.draw_line((X0, bottom), (X0 + 300, bottom), color=(0, 0, 0), width=1)
    REPORT["rule"] = bottom
    return _save(doc)


def _norm(s: str) -> str:
    return " ".join(s.split())


REPORT_BLOCKS = [
    ("titre1", TITLE1), ("titre2", TITLE2), ("paragraphe", " ".join(PARA1)),
    ("paragraphe", "".join(t for t, _k, _c in MIXED) + " " + " ".join(PARA2_REST)),
    *[("liste", item) for item in LIST],
    ("paragraphe", " ".join(PARA3)),
]


# ---- two columns ------------------------------------------------------------------

COLUMNS = {
    "gauche": [["Premier paragraphe de la colonne", "de gauche, sur trois lignes", "toutes de même taille."],
               ["Second paragraphe de gauche,", "lu avant toute la colonne", "de droite."]],
    "droite": [["Premier paragraphe de la colonne", "de droite, posé à la même", "hauteur que celui de gauche."],
               ["Second paragraphe de droite,", "le dernier de la page."]],
}


def columns_pdf() -> bytes:
    doc = pymupdf.open()
    page = doc.new_page(width=WIDTH, height=HEIGHT)
    _install(page, "T")
    for x, name in ((60.0, "gauche"), (320.0, "droite")):
        y = 100.0
        for para in COLUMNS[name]:
            y = _paragraph(page, x, y, 0, para, BODY, STEP) + 1.5 * BODY
    return _save(doc)


COLUMNS_BLOCKS = [("paragraphe", " ".join(p)) for side in ("gauche", "droite") for p in COLUMNS[side]]


# ---- Arial subset ------------------------------------------------------------------

SUBSET = ["Paragraphe en Arial réduite aux seules lettres", "employées par ce texte, comme le fait",
          "un logiciel qui exporte un document."]


def subset_pdf() -> bytes:
    doc = pymupdf.open()
    page = doc.new_page(width=WIDTH, height=HEIGHT)
    _install(page, "A")
    _paragraph(page, X0, 120, 0, SUBSET, 12, STEP, key="A")
    doc.subset_fonts()
    return _save(doc)


# ---- alignments ------------------------------------------------------------------

ALIGNED_WIDTH = 300.0
ALIGNED = {
    "centre": ["Un paragraphe centré sur la largeur", "du bloc, dont chaque ligne", "a son milieu au même endroit."],
    "droite": ["Un paragraphe aligné à droite dont", "les lignes finissent toutes", "au même bord droit."],
    "justifie": ["Un paragraphe justifié dont chaque ligne sauf la", "dernière va exactement d'un bord à l'autre du",
                 "bloc, comme dans un traitement de texte", "ordinaire."],
}


def aligned_pdf() -> bytes:
    doc = pymupdf.open()
    page = doc.new_page(width=WIDTH, height=HEIGHT)
    _install(page, "A")
    y = 100.0
    for align, lines in ALIGNED.items():
        y = _paragraph(page, X0, y, ALIGNED_WIDTH, lines, BODY, 1.5, align=align, key="A") + 2.5 * BODY
    return _save(doc)


ALIGNED_BLOCKS = [("paragraphe", " ".join(lines)) for lines in ALIGNED.values()]


# ---- rotated page ------------------------------------------------------------------

ROTATED_TITLE = "Page tournée"
ROTATED = ["Ce paragraphe est écrit sur une page tournée", "de quatre-vingt-dix degrés, et se lit",
           "pourtant à l'endroit à l'écran."]


def rotated_pdf() -> bytes:
    doc = pymupdf.open()
    page = doc.new_page(width=WIDTH, height=HEIGHT)
    page.set_rotation(90)
    m = page.derotation_matrix

    def line(x, y, text, size, font):
        page.insert_text(pymupdf.Point(x, y) * m, text, fontsize=size, fontname=font, rotate=90)

    line(72, 90, ROTATED_TITLE, 20, "hebo")
    y = 130.0
    for text in ROTATED:
        line(72, y, text, 12, "helv")
        y += STEP * 12
    return _save(doc)


ROTATED_BLOCKS = [("titre1", ROTATED_TITLE), ("paragraphe", " ".join(ROTATED))]


# ---- scan with a text layer ----------------------------------------------------------

SCAN = ["Texte d'un document scanné, posé sur", "l'image de la page entière."]


def scan_pdf() -> bytes:
    src = pymupdf.open()
    sp = src.new_page(width=WIDTH, height=HEIGHT)
    for i, text in enumerate(SCAN):
        sp.insert_text((X0, 120 + i * 16), text, fontsize=12, fontname="helv")
    pix = sp.get_pixmap(dpi=100)
    src.close()
    doc = pymupdf.open()
    page = doc.new_page(width=WIDTH, height=HEIGHT)
    page.insert_image(page.rect, stream=pix.tobytes("png"))
    for i, text in enumerate(SCAN):
        page.insert_text((X0, 120 + i * 16), text, fontsize=12, fontname="helv", render_mode=3)
    return _save(doc)


SCAN_BLOCKS = [("paragraphe", " ".join(SCAN))]


CASES = {
    "rapport": {"build": report_pdf, "page": 0, "blocks": REPORT_BLOCKS},
    "colonnes": {"build": columns_pdf, "page": 0, "blocks": COLUMNS_BLOCKS},
    "partielle": {"build": subset_pdf, "page": 0, "blocks": [("paragraphe", " ".join(SUBSET))]},
    "alignes": {"build": aligned_pdf, "page": 0, "blocks": ALIGNED_BLOCKS},
    "tournee": {"build": rotated_pdf, "page": 0, "blocks": ROTATED_BLOCKS},
    "scan": {"build": scan_pdf, "page": 0, "blocks": SCAN_BLOCKS},
}

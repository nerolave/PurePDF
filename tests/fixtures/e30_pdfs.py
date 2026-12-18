"""PDF files of step 30 (recette 30, point 5): flat forms for « Détecter les champs », and fields of standard formats.

Every function returns the bytes of a PDF made here (no binary file in git).
The flat form is drawn as another software would draw it: labels followed by
thin horizontal strokes, a line of ``_`` in the text, two empty address frames
(one ``re`` rectangle three lines high, one made of four separate strokes whose
bottom is also a stroke), boxes ☐ U+2610 in the text (font Segoe UI Symbol of
Windows), a small square drawn with its label on the right, a box of a symbol
font (ZapfDingbats ``o``), and traps: an underlined title, a table of full
strokes whose cells hold text, a frame holding text, a paragraph.

Coordinates in the docstrings are points of the page as shown, origin top left
(for the turned page, the rectangle is the one on screen; the engine works in
points of the unrotated page). « ~ » rectangles are approximate: the detection
may move each side by a few points.
"""

from __future__ import annotations

import os

import pymupdf

A4 = (595, 842)
SYMBOL_FONT = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts", "seguisym.ttf")

# What the detection must propose on the flat form (page as shown): name, kind,
# multiline, approximate rectangle. Read by the tests of the engine and of the page.
EXPECTED = (
    ("Nom", "text", False, (90, 104, 300, 122)),
    ("Prénom", "text", False, (100, 134, 300, 152)),
    ("Date de naissance", "text", False, (150, 164, 300, 182)),
    ("Ville", "text", False, (80, 198, 300, 213)),
    ("Adresse", "text", True, (50, 248, 400, 294)),
    ("Adresse de facturation", "text", False, (50, 328, 400, 350)),
    ("J'accepte les conditions", "checkbox", False, (50, 370, 60, 380)),
    ("Recevoir la newsletter", "checkbox", False, (50, 400, 60, 410)),
    ("Adhérent", "checkbox", False, (50, 422, 58, 430)),
)
# Where nothing may be proposed (page as shown): the underlined title, the table,
# the frame holding text, the paragraph.
TRAPS = (
    ("title", (50, 40, 230, 68)),
    ("table", (50, 470, 400, 530)),
    ("framed note", (50, 560, 400, 600)),
    ("paragraph", (50, 625, 545, 680)),
)


def _save(doc: pymupdf.Document) -> bytes:
    doc.subset_fonts()  # the symbol font is kept to its few glyphs
    data = doc.tobytes(garbage=3, deflate=True)
    doc.close()
    return data


def _symbol_font() -> str:
    if not os.path.exists(SYMBOL_FONT):
        raise RuntimeError(f"the symbol font {SYMBOL_FONT} is missing: the fixture needs it for U+2610")
    return SYMBOL_FONT


def _draw_flat_form(page: pymupdf.Page) -> None:
    """Draw the flat registration form on ``page``, in points of the page as shown:
    on a turned page every point goes through ``page.derotation_matrix`` and the
    text is turned with the page, so the form reads straight on screen."""
    page.insert_font(fontname="sym", fontfile=_symbol_font())
    m = page.derotation_matrix
    turn = page.rotation

    def text(point, value, **kw):
        page.insert_text(pymupdf.Point(point) * m, value, rotate=turn, **kw)

    def line(a, b, **kw):
        page.draw_line(pymupdf.Point(a) * m, pymupdf.Point(b) * m, **kw)

    def rect(r, **kw):
        page.draw_rect(pymupdf.Rect(r) * m, **kw)
    # trap: an underlined title
    title = "Fiche d'inscription"
    text((50, 60), title, fontsize=18)
    line((50, 64), (50 + pymupdf.get_text_length(title, fontsize=18), 64), width=0.8)
    # labels followed by thin strokes
    text((50, 120), "Nom :", fontsize=11)
    line((90, 122), (300, 122), width=0.5)
    text((50, 150), "Prénom :", fontsize=11)
    line((100, 152), (300, 152), width=0.5)
    text((50, 180), "Date de naissance :", fontsize=11)
    line((150, 182), (300, 182), width=0.5)
    # a line of underscores in the text
    text((50, 210), "Ville : " + "_" * 36, fontsize=11)
    # an empty frame three lines high, drawn as one rectangle
    text((50, 240), "Adresse :", fontsize=11)
    rect((50, 248, 400, 294), width=0.5)
    # an empty frame of one line, drawn as four strokes (its bottom is also a stroke)
    text((50, 320), "Adresse de facturation :", fontsize=11)
    for a, b in (((50, 328), (400, 328)), ((50, 350), (400, 350)), ((50, 328), (50, 350)),
                 ((400, 328), (400, 350))):
        line(a, b, width=0.5)
    # boxes: U+2610 in the text, a small square drawn, a box of a symbol font
    text((50, 380), "\u2610", fontsize=12, fontname="sym")
    text((68, 380), "J'accepte les conditions", fontsize=11)
    rect((50, 400, 60, 410), width=0.6)
    text((66, 409), "Recevoir la newsletter", fontsize=11)
    text((50, 430), "o", fontsize=11, fontname="zadb")
    text((66, 430), "Adhérent", fontsize=11)
    # trap: a table of full strokes whose cells hold text
    for y in (470, 490, 510, 530):
        line((50, y), (400, y), width=0.8)
    for x in (50, 250, 400):
        line((x, 470), (x, 530), width=0.8)
    for row, (a, b) in enumerate((("Formule", "Prix"), ("Simple", "10 euros"), ("Double", "18 euros"))):
        text((55, 484 + 20 * row), a, fontsize=10)
        text((255, 484 + 20 * row), b, fontsize=10)
    # trap: a frame holding text
    rect((50, 560, 400, 600), width=0.5)
    text((56, 584), "Note : les champs marqués sont obligatoires.", fontsize=10)
    # trap: a paragraph
    paragraph = ("Les informations recueillies servent à la gestion des inscriptions.",
                 "Elles ne sont transmises à aucun tiers et sont conservées un an.",
                 "Vous pouvez demander leur correction à tout moment.")
    for i, sentence in enumerate(paragraph):
        text((50, 640 + 16 * i), sentence, fontsize=10)


def flat_form() -> bytes:
    """The flat registration form, one A4 page, no field at all.

    Expected proposals (page as shown, points, origin top left), as ``EXPECTED``:
    ``Nom`` text ~[90, 104, 300, 122]; ``Prénom`` text ~[100, 134, 300, 152];
    ``Date de naissance`` text ~[150, 164, 300, 182]; ``Ville`` text over the
    underscores ~[80, 198, 300, 213]; ``Adresse`` text multiline [50, 248, 400, 294]
    (label above); ``Adresse de facturation`` text one line [50, 328, 400, 350]
    (label above; one proposal, not a second one for its bottom stroke);
    ``J'accepte les conditions`` checkbox on the ☐ ~[50, 370, 60, 380];
    ``Recevoir la newsletter`` checkbox [50, 400, 60, 410] (square drawn, label on
    the right); ``Adhérent`` checkbox on the ZapfDingbats box ~[50, 422, 58, 430].
    Nothing on the traps ``TRAPS``: the underlined title (y 40 to 68), the table
    of full strokes (y 470 to 530), the frame holding text (y 560 to 600), the
    paragraph (y 625 to 680).
    """
    doc = pymupdf.open()
    _draw_flat_form(doc.new_page(width=A4[0], height=A4[1]))
    return _save(doc)


def turned_form(rotation: int = 90) -> bytes:
    """The same flat form on a page turned by 90 degrees (``/Rotate 90``; 180 and
    270 by ``rotation``), drawn so that it reads straight on screen: for 90 the
    unrotated page is A4 landscape (842 x 595), the page shown A4 portrait. On
    screen the expected proposals and names are those of ``flat_form``
    (``EXPECTED``, rectangles as shown); the engine answers in points of the
    unrotated page (``rect * page.derotation_matrix``)."""
    doc = pymupdf.open()
    w, h = (A4[1], A4[0]) if rotation in (90, 270) else A4
    page = doc.new_page(width=w, height=h)
    page.set_rotation(rotation)
    _draw_flat_form(page)
    return _save(doc)


def scanned_page() -> bytes:
    """One A4 page holding only an image (the flat form rendered at 60 dpi), no text,
    no stroke: no proposal, ``none`` is ``"scan"``."""
    src = pymupdf.open()
    _draw_flat_form(src.new_page(width=A4[0], height=A4[1]))
    pix = src[0].get_pixmap(dpi=60, colorspace=pymupdf.csGRAY)
    src.close()
    doc = pymupdf.open()
    page = doc.new_page(width=A4[0], height=A4[1])
    page.insert_image(page.rect, stream=pix.tobytes("png"))
    return _save(doc)


def blank_page() -> bytes:
    """One blank A4 page: no proposal, ``none`` is ``"empty"``."""
    doc = pymupdf.open()
    doc.new_page(width=A4[0], height=A4[1])
    return _save(doc)


def mixed_pages() -> bytes:
    """Three pages: 0 the flat form, 1 the scanned page, 2 a blank page
    (``none`` null, ``"scan"``, ``"empty"``)."""
    doc = pymupdf.open()
    for data in (flat_form(), scanned_page(), blank_page()):
        with pymupdf.open("pdf", data) as part:
            doc.insert_pdf(part)
    return _save(doc)


def flat_form_20() -> bytes:
    """A flat form of 20 pages, each one the page of ``flat_form`` (9 proposals a
    page, 180 in all), for the measure of point 4 (detection under 3 seconds)."""
    doc = pymupdf.open()
    for _ in range(20):
        _draw_flat_form(doc.new_page(width=A4[0], height=A4[1]))
    return _save(doc)


# Fields of standard formats (point 10): name -> (rect, format script, keystroke script).
FORMAT_FIELDS = {
    "montant": ((150, 100, 300, 122), 'AFNumber_Format(2, 0, 0, 0, "", true);',
                'AFNumber_Keystroke(2, 0, 0, 0, "", true);'),
    "prix": ((150, 140, 300, 162), 'AFNumber_Format(2, 2, 0, 0, "", true);',
             'AFNumber_Keystroke(2, 2, 0, 0, "", true);'),
    "naissance": ((150, 180, 300, 202), 'AFDate_FormatEx("dd/mm/yyyy");',
                  'AFDate_KeystrokeEx("dd/mm/yyyy");'),
    "code_postal": ((150, 220, 300, 242), "AFSpecial_Format(0);", "AFSpecial_Keystroke(0);"),
    "majuscules": ((150, 260, 300, 282), "event.value = event.value.toUpperCase();",
                   "if (event.change == 'x') event.rc = false;"),
}


def format_fields() -> bytes:
    """One A4 page carrying text fields with the standard formats of point 10.

    ``montant`` [150, 100, 300, 122]: ``AFNumber_Format(2, 0, ...)`` (two decimals,
    style 0, 1,234.56); ``prix`` [150, 140, 300, 162]: ``AFNumber_Format(2, 2, ...)``
    (two decimals, style 2, 1.234,56); ``naissance`` [150, 180, 300, 202]:
    ``AFDate_FormatEx("dd/mm/yyyy")``; ``code_postal`` [150, 220, 300, 242]:
    ``AFSpecial_Format(0)``; ``majuscules`` [150, 260, 300, 282]: any other script,
    which stays ignored (its format reads ``none``). Each field has the
    matching keystroke action, written by PyMuPDF on the field dictionary (the
    parent of the widget), as a form of another software would. Each field sits on a thin stroke drawn under it
    (y = bottom of the field): the detection proposes none of them, the fields
    being there. One stroke without field, labelled ``Libre :`` ~[150, 304, 300, 322],
    is the only proposal of the page, named ``Libre``.
    """
    doc = pymupdf.open()
    page = doc.new_page(width=A4[0], height=A4[1])
    for name, (rect, fmt, stroke) in FORMAT_FIELDS.items():
        page.insert_text((50, rect[3] - 6), name.replace("_", " ").capitalize() + " :", fontsize=11)
        page.draw_line((rect[0], rect[3]), (rect[2], rect[3]), width=0.5)
        widget = pymupdf.Widget()
        widget.field_type = pymupdf.PDF_WIDGET_TYPE_TEXT
        widget.field_name = name
        widget.rect = pymupdf.Rect(rect)
        widget.text_font = "Helv"
        widget.text_fontsize = 0
        widget.script_format = fmt
        widget.script_stroke = stroke
        page.add_widget(widget)
    page.insert_text((50, 316), "Libre :", fontsize=11)
    page.draw_line((150, 322), (300, 322), width=0.5)
    return _save(doc)


# The three text fields of ``tabs_form``, in the order of /Annots: ``haut_droite`` is
# first in /Annots but second by rows; ``bas_gauche`` is third by rows, second by columns.
TABS_FIELDS = {"haut_droite": (320, 100, 470, 122), "haut_gauche": (72, 100, 222, 122),
               "bas_gauche": (72, 200, 222, 222)}


def tabs_form(tabs: str) -> bytes:
    """One A4 page of the three fields of ``TABS_FIELDS`` whose page carries ``/Tabs /<tabs>``
    (``R`` rows or ``C`` columns): the order of Tab differs from the order of /Annots (B02)."""
    doc = pymupdf.open()
    page = doc.new_page(width=A4[0], height=A4[1])
    for name, rect in TABS_FIELDS.items():
        widget = pymupdf.Widget()
        widget.field_type = pymupdf.PDF_WIDGET_TYPE_TEXT
        widget.field_name = name
        widget.rect = pymupdf.Rect(rect)
        page.add_widget(widget)
    doc.xref_set_key(page.xref, "Tabs", "/" + tabs)
    return _save(doc)

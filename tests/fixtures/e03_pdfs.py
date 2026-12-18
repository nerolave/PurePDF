"""PDF files and images of the step 03 tests, built by PyMuPDF (no binary file in git)."""

from __future__ import annotations

import os

import pymupdf

ORIGINAL_WORDS = "Texte d'origine"
FONT_FILE_CANDIDATES = ("times.ttf", "arial.ttf", "georgia.ttf", "verdana.ttf")


def _save(doc: pymupdf.Document) -> bytes:
    data = doc.tobytes(garbage=1, deflate=True)
    doc.close()
    return data


def embedded_font_file() -> str | None:
    """A TrueType file of Windows embedded whole in the original PDF, or None."""
    folder = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
    for name in FONT_FILE_CANDIDATES:
        path = os.path.join(folder, name)
        if os.path.isfile(path):
            return path
    return None


def pages_pdf(embed_font: bool = True) -> bytes:
    """Three pages: straight, rotated by 90, rotated by 270; each with its original text.

    With ``embed_font`` the original text is written in a whole TrueType font
    (resource ``F0``), the case where only the fonts added later may be subset.
    """
    doc = pymupdf.open()
    font = embedded_font_file() if embed_font else None
    for i, rotation in enumerate((0, 90, 270)):
        page = doc.new_page(width=595, height=842)
        page.draw_rect(pymupdf.Rect(40, 600, 300, 700), color=(0, 0, 0), fill=(0.9, 0.9, 0.2))
        if font:
            page.insert_font(fontname="F0", fontfile=font)
            page.insert_text((60, 80), f"{ORIGINAL_WORDS} page {i + 1}", fontname="F0", fontsize=14)
        else:
            page.insert_text((60, 80), f"{ORIGINAL_WORDS} page {i + 1}", fontsize=14)
        page.set_rotation(rotation)
    return _save(doc)


def _widget(page: pymupdf.Page, kind: int, name: str, rect, **attrs) -> None:
    widget = pymupdf.Widget()
    widget.field_type = kind
    widget.field_name = name
    widget.rect = pymupdf.Rect(rect)
    for key, value in attrs.items():
        setattr(widget, key, value)
    page.add_widget(widget)


def form_pdf() -> bytes:
    """Two pages of AcroForm fields: text, check box, radio group, combo, list, read only."""
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    page.insert_text((50, 40), "Formulaire page 1", fontsize=12)
    _widget(page, pymupdf.PDF_WIDGET_TYPE_TEXT, "nom", (50, 60, 300, 80), field_value="")
    _widget(page, pymupdf.PDF_WIDGET_TYPE_CHECKBOX, "accord", (50, 100, 66, 116))
    for state, rect in (("Oui", (50, 140, 66, 156)), ("Non", (100, 140, 116, 156))):
        _widget(page, pymupdf.PDF_WIDGET_TYPE_RADIOBUTTON, "reponse", rect, field_value=state)
    _widget(page, pymupdf.PDF_WIDGET_TYPE_COMBOBOX, "ville", (50, 180, 250, 200),
            choice_values=["Paris", "Lyon", "Marseille"], field_value="Paris")
    _widget(page, pymupdf.PDF_WIDGET_TYPE_TEXT, "fixe", (50, 220, 300, 240),
            field_value="Valeur fixe", field_flags=pymupdf.PDF_FIELD_IS_READ_ONLY)
    page = doc.new_page(width=595, height=842)
    page.insert_text((50, 40), "Formulaire page 2", fontsize=12)
    _widget(page, pymupdf.PDF_WIDGET_TYPE_LISTBOX, "couleur", (50, 60, 250, 120),
            choice_values=["Rouge", "Vert", "Bleu"])
    _widget(page, pymupdf.PDF_WIDGET_TYPE_TEXT, "remarque", (50, 140, 300, 160))
    # The radio buttons start with no button on (PyMuPDF writes the state given).
    for widget in doc[0].widgets():
        if widget.field_type == pymupdf.PDF_WIDGET_TYPE_RADIOBUTTON:
            doc.xref_set_key(widget.xref, "AS", "/Off")
            kind, parent = doc.xref_get_key(widget.xref, "Parent")
            if kind == "xref":
                doc.xref_set_key(int(parent.split()[0]), "V", "/Off")
    return _save(doc)


def _add_xfa(doc: pymupdf.Document) -> None:
    xfa = doc.get_new_xref()
    doc.update_object(xfa, "<<>>")
    doc.update_stream(xfa, b'<xdp:xdp xmlns:xdp="http://ns.adobe.com/xdp/"></xdp:xdp>')
    catalog = doc.pdf_catalog()
    kind, value = doc.xref_get_key(catalog, "AcroForm")
    if kind == "xref":
        doc.xref_set_key(int(value.split()[0]), "XFA", f"{xfa} 0 R")
    elif kind == "dict":
        doc.xref_set_key(catalog, "AcroForm/XFA", f"{xfa} 0 R")
    else:
        doc.xref_set_key(catalog, "AcroForm", f"<</Fields[]/XFA {xfa} 0 R>>")


def xfa_only_pdf() -> bytes:
    """An AcroForm with no field and an XFA key: a pure XFA form."""
    doc = pymupdf.open()
    doc.new_page(width=595, height=842).insert_text((50, 60), "Formulaire XFA", fontsize=12)
    _add_xfa(doc)
    return _save(doc)


def hybrid_pdf() -> bytes:
    """AcroForm fields plus an XFA key."""
    doc = pymupdf.open(stream=form_pdf(), filetype="pdf")
    _add_xfa(doc)
    return _save(doc)


def png_alpha() -> bytes:
    """80 x 40: left half opaque blue, right half fully transparent."""
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 80, 40), 1)
    pix.set_rect(pix.irect, (255, 255, 255, 0))
    pix.set_rect(pymupdf.IRect(0, 0, 40, 40), (0, 0, 255, 255))
    return pix.tobytes("png")


def jpeg_image() -> bytes:
    """60 x 30: left half red, right half green (tells left from right after rotation)."""
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 60, 30), 0)
    pix.set_rect(pix.irect, (0, 200, 0))
    pix.set_rect(pymupdf.IRect(0, 0, 30, 30), (220, 0, 0))
    return pix.tobytes("jpeg")


def not_image() -> bytes:
    return b"This is plain text, not an image.\n" * 4


def fake_png() -> bytes:
    """The PNG signature followed by garbage: the extension and the magic lie."""
    return b"\x89PNG\r\n\x1a\n" + b"\x00garbage" * 20

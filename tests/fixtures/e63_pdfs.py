"""PDF files of the step 63 tests (form data in JSON), built by PyMuPDF (no binary file in git)."""

from __future__ import annotations

import pymupdf

OWNER = "Proprio-63x"


def _save(doc: pymupdf.Document, **kwargs) -> bytes:
    data = doc.tobytes(garbage=1, deflate=True, **kwargs)
    doc.close()
    return data


def _widget(page: pymupdf.Page, kind: int, name: str, rect, **attrs) -> None:
    widget = pymupdf.Widget()
    widget.field_type = kind
    widget.field_name = name
    widget.rect = pymupdf.Rect(rect)
    for key, value in attrs.items():
        setattr(widget, key, value)
    page.add_widget(widget)


def _png() -> bytes:
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 40, 20), False)
    pix.set_rect(pix.irect, (20, 20, 120))
    return pix.tobytes("png")


def _form(doc: pymupdf.Document) -> None:
    W = pymupdf
    page = doc.new_page(width=595, height=842)
    page.insert_text((50, 40), "Formulaire page 1", fontsize=12)
    _widget(page, W.PDF_WIDGET_TYPE_TEXT, "nom", (50, 60, 300, 80), field_value="", text_maxlen=20)
    _widget(page, W.PDF_WIDGET_TYPE_TEXT, "adresse", (50, 90, 300, 140), field_value="",
            field_flags=W.PDF_TX_FIELD_IS_MULTILINE)
    _widget(page, W.PDF_WIDGET_TYPE_CHECKBOX, "accord", (50, 150, 66, 166))
    for state, rect in (("Oui", (50, 180, 66, 196)), ("Non", (100, 180, 116, 196))):
        _widget(page, W.PDF_WIDGET_TYPE_RADIOBUTTON, "reponse", rect, field_value=state)
    _widget(page, W.PDF_WIDGET_TYPE_COMBOBOX, "ville", (50, 210, 250, 230),
            choice_values=["Paris", "Lyon", "Marseille"], field_value="")
    _widget(page, W.PDF_WIDGET_TYPE_TEXT, "fixe", (50, 240, 300, 260),
            field_value="Valeur fixe", field_flags=W.PDF_FIELD_IS_READ_ONLY)
    page = doc.new_page(width=595, height=842)
    page.insert_text((50, 40), "Formulaire page 2", fontsize=12)
    _widget(page, W.PDF_WIDGET_TYPE_LISTBOX, "couleur", (50, 60, 250, 120),
            choice_values=["Rouge", "Vert", "Bleu"])
    _widget(page, W.PDF_WIDGET_TYPE_SIGNATURE, "signature", (50, 140, 250, 200))
    page.insert_image(pymupdf.Rect(60, 150, 200, 190), stream=_png())
    _widget(page, W.PDF_WIDGET_TYPE_SIGNATURE, "visa", (300, 140, 500, 200))
    # The radio buttons start with no button on (PyMuPDF writes the state given).
    for widget in doc[0].widgets():
        if widget.field_type == W.PDF_WIDGET_TYPE_RADIOBUTTON:
            doc.xref_set_key(widget.xref, "AS", "/Off")
            kind, parent = doc.xref_get_key(widget.xref, "Parent")
            if kind == "xref":
                doc.xref_set_key(int(parent.split()[0]), "V", "/Off")


def form_pdf() -> bytes:
    """Two pages: text (limit 20), multiline text, check box, radio group, combo box, read only
    text; page 2 a list, a signed signature field (an image in it) and an unsigned one."""
    doc = pymupdf.open()
    _form(doc)
    return _save(doc)


def protected_form_pdf() -> bytes:
    """The same form, protected by an owner password that forbids to fill the form."""
    doc = pymupdf.open()
    _form(doc)
    perms = pymupdf.PDF_PERM_PRINT | pymupdf.PDF_PERM_COPY
    return _save(doc, encryption=pymupdf.PDF_ENCRYPT_AES_256, owner_pw=OWNER, user_pw="",
                 permissions=perms)


def plain_pdf() -> bytes:
    """One page of text, no form field."""
    doc = pymupdf.open()
    doc.new_page(width=595, height=842).insert_text((50, 60), "Sans formulaire", fontsize=12)
    return _save(doc)

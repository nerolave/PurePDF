"""PDF files of the step 52 tests, built by PyMuPDF (no real PDF is ever read)."""

from __future__ import annotations

import pymupdf

TITLE = "Rapport annuel 2026"
PASSWORD = "e52-Mot-De-Passe-7731"
FIELD_VALUE = "VALEUR-REPERE-E52-9137"
# a first line that holds every character Windows refuses in a name, and longer than the bound
LONG_LINE = 'Devis: client <Durand> "urgent" a/b\\c|d?e*f ' + "tres long " * 15


def _save(doc: pymupdf.Document, **kwargs) -> bytes:
    data = doc.tobytes(**kwargs)
    doc.close()
    return data


def healthy(pages: int = 3, title: str | None = TITLE) -> bytes:
    """A few pages, a word on each, a title in the metadata."""
    doc = pymupdf.open()
    for i in range(pages):
        doc.new_page(width=595, height=842).insert_text((72, 100), f"page numero {i + 1}", fontsize=20)
    if title is not None:
        doc.set_metadata({"title": title})
    return _save(doc, garbage=3, deflate=True)


def untitled_long_line() -> bytes:
    """No metadata; its first line of text holds forbidden characters and passes the bound."""
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    page.insert_textbox(pymupdf.Rect(36, 36, 4000, 200), LONG_LINE, fontsize=6)
    doc.new_page(width=595, height=842).insert_text((72, 100), "seconde page", fontsize=20)
    return _save(doc)


def no_text() -> bytes:
    """No metadata, no text at all: a drawn rectangle only."""
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    page.draw_rect(pymupdf.Rect(100, 100, 300, 300), color=(0, 0, 1))
    return _save(doc)


def protected() -> bytes:
    """Protected by an opening password, PASSWORD."""
    doc = pymupdf.open()
    for i in range(2):
        doc.new_page(width=595, height=842).insert_text((72, 100), f"secret {i + 1}", fontsize=20)
    return _save(doc, encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw=PASSWORD,
                 owner_pw=PASSWORD + "-owner", permissions=-1)


def with_field() -> bytes:
    """A text field filled with FIELD_VALUE."""
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    widget = pymupdf.Widget()
    widget.field_type = pymupdf.PDF_WIDGET_TYPE_TEXT
    widget.field_name = "nom"
    widget.field_value = FIELD_VALUE
    widget.rect = pymupdf.Rect(72, 72, 300, 100)
    page.add_widget(widget)
    return _save(doc)


def truncated() -> bytes:
    """The bytes of a healthy PDF cut before their end: MuPDF rebuilds it at the reading."""
    data = healthy(pages=4)
    cut = data[: int(len(data) * 0.8)]
    return cut

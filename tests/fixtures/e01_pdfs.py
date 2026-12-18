"""PDF files of the step 01 tests, built by PyMuPDF (no real PDF leaves the machine)."""

from __future__ import annotations

import pymupdf

PASSWORD = "s3cret-pass"
OWNER_PASSWORD = "owner-pass-9"
PAGE_WORDS = ["alpha", "bravo", "charlie"]
ROTATED_WORD = "rotation"


def _save(doc: pymupdf.Document, **kwargs) -> bytes:
    data = doc.tobytes(**kwargs)
    doc.close()
    return data


def simple_pdf(word: str = "Bonjour") -> bytes:
    doc = pymupdf.open()
    doc.new_page(width=595, height=842).insert_text((72, 100), word, fontsize=24)
    return _save(doc)


def multi_page_pdf(words=PAGE_WORDS) -> bytes:
    """One page per word, the word written on its page."""
    doc = pymupdf.open()
    for i, word in enumerate(words):
        doc.new_page(width=595, height=842).insert_text((72 + 30 * i, 150 + 40 * i), word, fontsize=28)
    return _save(doc)


def rotated_pdf() -> bytes:
    """Page 1 straight with "droite", page 2 rotated by 90 degrees with ROTATED_WORD."""
    doc = pymupdf.open()
    doc.new_page(width=595, height=842).insert_text((100, 200), "droite", fontsize=28)
    page = doc.new_page(width=595, height=842)
    page.insert_text((120, 260), ROTATED_WORD, fontsize=28)
    page.set_rotation(90)
    return _save(doc)


def encrypted_pdf(password: str = PASSWORD) -> bytes:
    """AES 256, with a user password and a distinct owner password."""
    doc = pymupdf.open()
    doc.new_page().insert_text((72, 100), "confidentiel", fontsize=24)
    return _save(doc, encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw=password,
                 owner_pw=OWNER_PASSWORD,
                 permissions=pymupdf.PDF_PERM_PRINT | pymupdf.PDF_PERM_COPY)


def restricted_pdf() -> bytes:
    """Encrypted with restrictions only: no password to open, owner password unknown."""
    doc = pymupdf.open()
    doc.new_page().insert_text((72, 100), "restreint", fontsize=24)
    return _save(doc, encryption=pymupdf.PDF_ENCRYPT_AES_128, user_pw="",
                 owner_pw=OWNER_PASSWORD, permissions=pymupdf.PDF_PERM_PRINT)


def signed_pdf() -> bytes:
    """A PDF whose AcroForm declares SigFlags 3 (signatures exist, append only)."""
    doc = pymupdf.open()
    doc.new_page().insert_text((72, 100), "signé", fontsize=24)
    doc.xref_set_key(doc.pdf_catalog(), "AcroForm", "<< /Fields [] /SigFlags 3 >>")
    return _save(doc)


def not_pdf() -> bytes:
    return b"This is a plain text file, not a PDF.\n"

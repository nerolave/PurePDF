"""PDF files of the lot M3 tests of step 25, built by PyMuPDF (no real PDF leaves the machine)."""

from __future__ import annotations

import pymupdf

USER_PASSWORD = "user-pass-25"
OWNER_PASSWORD = "owner-pass-25"
WORDS = ["alpha", "bravo", "charlie"]


def words_pdf(words=WORDS, **save) -> bytes:
    """One page per word, the word written on its page."""
    doc = pymupdf.open()
    for word in words:
        doc.new_page(width=595, height=842).insert_text((72, 120), word, fontsize=28)
    data = doc.tobytes(**save)
    doc.close()
    return data


def restricted(permissions: int) -> bytes:
    """Restrictions only (no password to open), owner password unknown to the editor."""
    return words_pdf(encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="", owner_pw=OWNER_PASSWORD,
                     permissions=permissions)


def user_protected(permissions: int) -> bytes:
    """A password to open (USER_PASSWORD) and a distinct owner password."""
    return words_pdf(encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw=USER_PASSWORD,
                     owner_pw=OWNER_PASSWORD, permissions=permissions)


NO_COPY = pymupdf.PDF_PERM_PRINT
COPY = pymupdf.PDF_PERM_PRINT | pymupdf.PDF_PERM_COPY

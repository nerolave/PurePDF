"""A bold header of numbers in a row (1, 2, 3) is the header of another table."""

from __future__ import annotations

import pymupdf
import pytest

from app.engine import document, tableaux
from fixtures import e74_pdfs as F


def joined(pages, deco=None, top=100, **kw):
    """The pages that the whole first table covers."""
    doc = pymupdf.open()
    for n, rows in enumerate(pages):
        page = F.new_page(doc)
        if deco:
            deco(page, n)
        F.draw(page, rows, top, bold_head=True, **kw)
    document.close()
    document.open_bytes(F.done(doc), name="x.pdf")
    return [p["page"] for p in tableaux.whole(0, 1)["pieces"]]


def test_a_bold_header_of_numbers_in_a_row():
    first = [["Agent", "Lundi", "Mardi", "Jeudi"], ["Luc", "x", "y", "z"], ["Eve", "x", "y", "z"]]
    then = [["Machine", "1", "2", "3"], ["Presse", "a", "b", "c"], ["Tour", "d", "e", "f"]]
    assert joined([first, then]) == [0]


def test_a_bold_carried_total_goes_on():
    first = [["Compte", "Débit", "Crédit", "Solde"]] + [[f"Compte {i}", str(100 + i), str(7 * i), "12"] for i in range(26)]
    then = [["Report", "2925", "2275", "312"], ["Caisse", "14", "20", "9"], ["Banque", "31", "8", "4"]]
    assert joined([first, then]) == [0, 1]

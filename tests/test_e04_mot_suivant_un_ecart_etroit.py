"""Defect (security pass of tour 6, step 04): B23 still holds when the old text left a gap
under 0.15 of the size before the next word.

``_room`` keeps before the next word a gap of 0.2 of the size, "or the gap the old text
left when it is smaller". When that gap is under the 0.15 of the size at which MuPDF
splits two words (a narrow space: U+202F of Segoe UI, 0.137 em, the thousands separator
of the French locale of Windows; a negative word spacing ``Tw``), the first correction
ends that close to the next word, whether it was reduced or not. The correction of the
next word, written right after it in the content, is then read glued to it as one word,
and the neighbour check refuses it ("neighbour word ... changed", operation_failed 422).
In the original file the two words are apart: a real space character separates them.

Expected (recipe point 5, attendu of B23): validating the new text replaces the
selection; the first correction stays as written and both read as separate words.
"""

from __future__ import annotations

import os

import pymupdf
import pytest

from app.engine import document, textedit

SEGOE = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts", "segoeui.ttf")


def _helvetica_tw() -> bytes:
    """'Objet Facture du mois' in Helvetica 12 with -1.7 Tw: spaces of 1.64 pt (0.137 em)."""
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    font = doc.get_new_xref()
    doc.update_object(font, "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica "
                            "/Encoding /WinAnsiEncoding >>")
    doc.xref_set_key(page.xref, "Resources", f"<< /Font << /F1 {font} 0 R >> >>")
    x = doc.get_new_xref()
    doc.update_object(x, "<<>>")
    doc.update_stream(x, b"BT /F1 12 Tf -1.7 Tw 1 0 0 1 72 742 Tm (Objet Facture du mois) Tj ET")
    doc.xref_set_key(page.xref, "Contents", f"{x} 0 R")
    return doc.tobytes(garbage=3, deflate=True)


def _segoe_amount() -> bytes:
    """'Montant : 1 234,56 € TTC' in Segoe UI, U+202F between the thousands."""
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    page.insert_font(fontname="F0", fontfile=SEGOE)
    page.insert_text((72, 150), "Montant : 1\u202f234,56\u00a0€ TTC", fontsize=12, fontname="F0")
    return doc.tobytes(garbage=3, deflate=True)


def _word(text: str) -> textedit.Word:
    with document.locked() as doc:
        hits = [w for w in textedit.page_words(doc[0]) if w.text == text]
    assert len(hits) == 1, (text, hits)
    return hits[0]


def _centre(text: str) -> list:
    r = _word(text).rect
    return [[(r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2]]


@pytest.mark.parametrize("build, first, first_new, second, second_new", [
    pytest.param(_helvetica_tw, "Objet", "Jeanpierre", "Facture", "EUR", id="tw-reduced"),
    pytest.param(_helvetica_tw, "Objet", "Objet", "Facture", "EUR", id="tw-same-width"),
    pytest.param(_segoe_amount, "1", "2", "234,56", "250,00", id="segoe-u202f",
                 marks=pytest.mark.skipif(not os.path.exists(SEGOE), reason="no Segoe UI")),
])
def test_next_word_after_a_narrow_gap_is_corrected(build, first, first_new, second, second_new):
    document.open_bytes(build(), name="narrow.pdf", discard=True)
    # precondition, read apart: two separate words, a gap under 0.15 of the size
    a, b = _word(first), _word(second)
    gap = b.rect.x0 - a.rect.x1
    assert 0 < gap < 0.15 * a.span["size"], (gap, a.span["size"])
    textedit.replace(0, _centre(first), first_new, document.info()["revision"])
    with document.locked() as doc:
        assert first_new in [w.text for w in textedit.page_words(doc[0])]

    try:
        textedit.replace(0, _centre(second), second_new, document.info()["revision"])
    except document.DocumentError as exc:
        pytest.fail(f"correction of {second!r} after {first!r} refused: "
                    f"{exc.code} {exc.__cause__ or exc.detail}")
    with document.locked() as doc:
        words = [w.text for w in textedit.page_words(doc[0])]
    assert first_new in words and second_new in words, words

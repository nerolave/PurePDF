"""Defect B30 of step 25 (04/B26): a whole CFF font shows its raw name, its subset a readable one.

The field Police of the panel « Corriger le texte » showed « NimbusRoman-Regular » for
Nimbus Roman embedded whole and « Nimbus Roman Regular (partielle) » for its subset: the
name was that of the span (the PostScript name of the font file for a whole font), not the
``BaseFont`` of the font object. Arial embedded whole showed « ArialMT » against « Arial
Regular (partielle) » the same way.

Expected: the same readable name in both cases, the subset marked (partielle) only, in
the description of ``locate`` (what the panel shows) and in the original font a
replacement warning names. The name a font has in the text extraction is unchanged.
"""

from __future__ import annotations

import pytest

from app.engine import document, textedit
from fixtures import e04_pdfs

PAIRS = {
    "cff": (e04_pdfs.cff_full_pdf, e04_pdfs.cff_subset_pdf, "Nimbus Roman Regular"),
    "truetype": (e04_pdfs.arial_full_pdf, e04_pdfs.arial_subset_pdf, "Arial Regular"),
}


def _locate(build) -> dict:
    document.open_bytes(build(), name="x.pdf")
    with document.locked() as doc:
        w = next(w for w in doc[0].get_text("words") if w[4] == "Facture")
    return textedit.locate(0, [[(w[0] + w[2]) / 2, (w[1] + w[3]) / 2]])


@pytest.mark.parametrize("kind", list(PAIRS))
def test_whole_and_subset_fonts_show_the_same_name(kind):
    whole, subset, name = PAIRS[kind]
    a = _locate(whole)
    document.close()
    b = _locate(subset)
    assert (a["font"], a["partial"]) == (name, False)
    assert (b["font"], b["partial"]) == (name, True)


def test_a_replacement_warning_names_the_readable_font():
    a = _locate(e04_pdfs.cff_full_pdf)
    with document.locked() as doc:
        w = next(w for w in doc[0].get_text("words") if w[4] == "Facture")
    # ₪ is not in Nimbus Roman (Times New Roman has it): a replacement font writes it
    result = textedit.replace(0, [[(w[0] + w[2]) / 2, (w[1] + w[3]) / 2]], "₪mega",
                              document.info()["revision"])
    assert result["substituted"] is True
    assert result["original_font"] == a["font"] == "Nimbus Roman Regular"

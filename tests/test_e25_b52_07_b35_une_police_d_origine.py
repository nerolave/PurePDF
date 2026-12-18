"""Defect B52 of step 25 (07/B35): an original font without U+0020 in its ToUnicode read
back the spaces of the rewritten paragraph as U+00A0.

An Arial cut by ``subset_fonts``, each word placed alone, has a ToUnicode with U+00A0
and no U+0020. Rewriting the paragraph with one word changed, aligned left or justified,
gave 'Paragraphe\\xa0sans\\xa0une' at tour 7 of step 07.

Expected: the spaces read back as in the original, U+0020. Replayed on 4b0af17: the
defect no longer shows (``_blank_space`` writes no space glyph that reads U+00A0), so
this test keeps the behaviour.
"""

from __future__ import annotations

import os

import pymupdf
import pytest

from app.engine import document, fonts, richtext
from fixtures import e25_m1_pdfs

pytestmark = pytest.mark.skipif(not os.path.exists("C:/Windows/Fonts/arial.ttf"),
                                reason="needs the Arial of Windows")

NBSP = chr(0xA0)


def test_the_built_font_has_no_space_in_its_tounicode():
    doc = pymupdf.open("pdf", e25_m1_pdfs.spaceless_subset_pdf())
    xref = doc[0].get_fonts(full=True)[0][0]
    kind, value = doc.xref_get_key(xref, "ToUnicode")
    read = fonts._parse_tounicode(doc.xref_stream(int(value.split()[0])))
    assert kind == "xref" and " " not in read and NBSP in read


@pytest.mark.parametrize("align", ["gauche", "justifie"])
def test_the_spaces_of_the_rewritten_paragraph_read_u0020(align):
    document.open_bytes(e25_m1_pdfs.spaceless_subset_pdf(), name="sans_espace.pdf")
    a = richtext.analyze(0)
    b = a["blocks"][0]
    new = [dict({k: s[k] for k in ("size", "bold", "italic", "color")}, font=s["font_id"],
                text=s["text"].replace("aucune", "une")) for s in b["spans"]]
    out = richtext.edit(0, [ln["rect"] for ln in b["lines"]], new, revision=a["revision"], align=align,
                        line_height=b.get("line_height"))
    assert out["substitutions"] == []
    with document.locked() as doc:
        text = doc[0].get_text()
    assert NBSP not in text, repr(text)
    want = " ".join(e25_m1_pdfs.SPACELESS_LINES).replace("aucune", "une")
    assert " ".join(text.split()) == want

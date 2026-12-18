"""Recipe point 13 (justified) and point 12 (the new text read back by page.get_text()):
a justified paragraph rewritten in its original font reads one space between two words.

Defect: since a word followed by another ends with a real space glyph (B31), a font whose
space glyph reads U+00A0 through its ToUnicode (the Arial of the "alignes" fixture, put by
insert_font) gets, on every justified line, that glyph and then the space MuPDF adds for
the wide gap: page.get_text() reads "Un\\xa0 texte\\xa0 neuf" instead of one space. Before
the round the same edit read "Un texte neuf".

Expected: on every line of the rewritten justified block, get_text() reads a single blank
between two words, never two blanks in a row.
"""

from __future__ import annotations

import re

import pymupdf

from app.engine import document, richtext
from test_e07_richtext import norm, open_case, plain, rects

TEXT = ("Un texte neuf assez long pour tenir sur plusieurs lignes du bloc afin que chaque "
        "alignement se mesure ligne par ligne sans ambiguïté aucune.")


def test_a_justified_paragraph_in_its_original_font_reads_one_space_between_words():
    a = open_case("alignes")
    b = a["blocks"][2]
    assert b["align"] == "justifie"
    out = richtext.edit(0, rects(b), plain(b, TEXT), revision=a["revision"], align="justifie",
                        line_height=1.5)
    # preconditions: the original font wrote, the block is justified over several lines
    assert out["substitutions"] == []
    got = richtext.analyze(0)["blocks"][2]
    assert norm(got["text"]) == norm(TEXT) and got["align"] == "justifie" and len(got["lines"]) >= 3
    with document.locked() as doc:
        text = doc[0].get_text(clip=pymupdf.Rect(got["rect"]) + (-1, -1, 1, 1))
    doubled = [line for line in text.split("\n") if re.search(r"[ \xa0]{2,}", line)]
    assert not doubled, doubled

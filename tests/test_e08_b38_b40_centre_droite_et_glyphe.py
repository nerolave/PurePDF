"""Recipe points 16 and 17 of step 08 (B38 and B40 of 07), the cases the tests of 07 leave out.

Point 16: a word of a fixed pitch font set to 20 or 28 pt in the middle of the centred and
the right aligned paragraphs of the "alignes" fixture stays one block at analysis (the
test of 07 covers the justified paragraph only).

Point 17: the space after a larger word, held by the next normal passage, stays within
1.5 times the gap between two normal words when the font of the word writes a real space
glyph (Arial of the list; the test of 07 uses the Times of "rapport", which writes none),
and the page still reads the two words apart.
"""

from __future__ import annotations

import re

import pytest

from app.engine import document, richtext
from test_e07_b38_un_mot_d_une_police_a import _split
from test_e07_richtext import norm, open_case, passages, rects


def _gap(words: list, left: str, right: str) -> float:
    for a, b in zip(words, words[1:]):
        if a[4] == left and b[4] == right and abs(a[3] - b[3]) < 30:
            return b[0] - a[2]
    raise RuntimeError(f"no {left!r} followed by {right!r}")


@pytest.mark.parametrize("font,size", [("win:consola.ttf", 28.0), ("win:consola.ttf", 20.0),
                                       ("win:cour.ttf", 28.0), ("cour", 28.0)])
@pytest.mark.parametrize("align,word", [("centre", "chaque"), ("droite", "lignes")])
def test_a_larger_fixed_pitch_word_keeps_a_centred_or_right_paragraph_one_block(align, word, font, size):
    a = open_case("alignes")
    b = next(x for x in a["blocks"] if x["align"] == align)
    # precondition: the paragraph holds the word, in one block of three lines at least
    if word not in b["text"].replace("\xa0", " ").split() or len(b["lines"]) < 3:
        raise RuntimeError(f"unexpected block {b['text']!r}")
    text = norm(b["text"])
    richtext.edit(0, rects(b), _split(passages(b, underline=False), word, font=font, size=size),
                  revision=a["revision"], align=align, line_height=b.get("line_height"))
    after = richtext.analyze(0)
    found = [norm(x["text"]) for x in after["blocks"] if norm(x["text"]) and norm(x["text"]) in text]
    assert text in found, found


@pytest.mark.parametrize("size", [20.0, 36.0])
def test_the_space_after_a_larger_word_with_a_space_glyph_is_not_widened(size):
    a = open_case("alignes")
    b = next(x for x in a["blocks"] if x["align"] == "centre")
    # the whole paragraph in Arial of the list, which writes a blank space glyph
    ps = passages(b, underline=False, font="win:arial.ttf")
    # precondition: "largeur" is followed by " du" in the same normal passage
    if "largeur du" not in b["text"].replace("\xa0", " "):
        raise RuntimeError(f"unexpected block {b['text']!r}")
    richtext.edit(0, rects(b), _split(ps, "largeur", size=size), revision=a["revision"],
                  align="centre", line_height=b.get("line_height"))
    with document.locked() as doc:
        words = doc[0].get_text("words")
        text = norm(doc[0].get_text())
        stream = b"".join(doc.xref_stream(x) for x in doc[0].get_contents())
    assert "largeur du" in text, text[:300]
    # precondition of the case: Arial of the list writes its space glyph (``_gap``)
    if not re.search(rb"<[0-9a-f]*0003> Tj", stream):
        raise RuntimeError("no space glyph written: the case does not exercise the glyph path")
    normal = _gap(words, "centré", "sur")
    after = _gap(words, "largeur", "du")
    assert after <= 1.5 * normal, (round(after, 2), round(normal, 2))

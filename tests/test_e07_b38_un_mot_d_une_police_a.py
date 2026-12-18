"""Recipe points 12 and 13 (B15 with another font): a word of a fixed pitch font set
larger in the middle of a paragraph cuts the block read back after writing.

Defect: in the justified paragraph of the "alignes" fixture (Arial 11 pt), the user takes
one word, "dernière", and gives it a fixed pitch font of the list (Consolas, Courier New,
Courier) at 20 or 28 pt. The write passes, but the analysis of the page then reads two
"paragraphe" blocks instead of one: the paragraph is cut after the line of the larger word.
The same word at 28 pt in Arial or Georgia stays one block. A second click on the paragraph
then opens only half of it.

Expected: the analysis returns one block whose read back text is the new text (point 12),
as for a larger passage in the page font (B15).
"""

from __future__ import annotations

import pytest

from app.engine import richtext
from test_e07_richtext import norm, open_case, passages, rects


def _split(ps: list, word: str, **style) -> list:
    out, done = [], False
    for p in ps:
        i = -1 if done else p["text"].find(word)
        if i < 0:
            out.append(p)
            continue
        done = True
        if i:
            out.append(dict(p, text=p["text"][:i]))
        out.append(dict(p, text=word, **style))
        if p["text"][i + len(word):]:
            out.append(dict(p, text=p["text"][i + len(word):]))
    return out


@pytest.mark.parametrize("font,size", [("win:consola.ttf", 28.0), ("win:consola.ttf", 20.0),
                                       ("win:cour.ttf", 28.0), ("cour", 28.0)])
def test_a_larger_fixed_pitch_word_keeps_the_paragraph_one_block(font, size):
    a = open_case("alignes")
    b = next(x for x in a["blocks"] if x["align"] == "justifie")
    # precondition: the justified paragraph holds the word, in one block of three lines at least
    if "dernière" not in b["text"].split() or len(b["lines"]) < 3:
        raise RuntimeError(f"unexpected block {b['text']!r}")
    text = norm(b["text"])
    new = _split(passages(b, underline=False), "dernière", font=font, size=size)
    richtext.edit(0, rects(b), new, revision=a["revision"], align="justifie",
                  line_height=b.get("line_height"))
    after = richtext.analyze(0)
    found = [norm(x["text"]) for x in after["blocks"] if norm(x["text"]) and norm(x["text"]) in text]
    assert text in found, found

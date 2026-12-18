"""B05 of step 08: a word set larger that ends alone on its line (recipe point 16, B38 of 07).

Defect (candidate): ``_continues`` of richtext.py refuses a line whose size differs by
more than 0.5 pt from the line above; a line that holds the larger word alone has the
size of that word, so the paragraph would be read back as two blocks, and a second edit
of the paragraph would open half of it.

Expected: written with one word large enough to stand alone on a line, the paragraph is
read back as one block, its text whole and in order; edited again (another word changed),
no word is lost, doubled, or laid over another one.
"""

from __future__ import annotations

import pymupdf
import pytest

from app.engine import document, richtext
from fixtures import e08_pdfs
from test_e07_b38_un_mot_d_une_police_a import _split
from test_e07_richtext import norm, passages, rects

WORD = "remarquable"


def _open() -> dict:
    document.open_bytes(e08_pdfs.lone_word_pdf(), name="mot_seul.pdf")
    return richtext.analyze(0)


def _words() -> list:
    with document.locked() as doc:
        return [w for w in doc[0].get_text("words")]


def _overlaps(words: list, allowed: float) -> list:
    """Pairs of words whose boxes overlap by more than ``allowed`` points across: the
    boxes of MuPDF go from the ascender to the descender of the font, so two lines of
    the original paragraph already overlap by that much."""
    rects_ = [(w[4], pymupdf.Rect(w[:4])) for w in words]
    out = []
    for i, (a, ra) in enumerate(rects_):
        for b, rb in rects_[i + 1:]:
            inter = ra & rb
            if not inter.is_empty and inter.width > 0.5 and inter.height > allowed + 0.5:
                out.append((a, b, round(inter.height, 2)))
    return out


@pytest.mark.parametrize("size", [40.0, 48.0])
def test_a_larger_word_alone_on_its_line_keeps_the_paragraph_one_block(size):
    a = _open()
    (b,) = a["blocks"]
    text = norm(b["text"])
    assert WORD in text.split() and len(b["lines"]) == 3
    allowed = b["lines"][0]["rect"][3] - b["lines"][1]["rect"][1]
    richtext.edit(0, rects(b), _split(passages(b), WORD, size=size),
                  revision=a["revision"], line_height=b.get("line_height"))

    # the larger word is alone on its line
    words = _words()
    line_of = {(w[5], w[6]) for w in words if w[4] == WORD}
    assert len(line_of) == 1
    assert [w[4] for w in words if (w[5], w[6]) in line_of] == [WORD]
    assert not _overlaps(words, allowed), _overlaps(words, allowed)

    after = richtext.analyze(0)
    blocks = [norm(x["text"]) for x in after["blocks"] if norm(x["text"])]
    assert blocks == [text], blocks

    # edit the paragraph again: another word changed, the larger word kept
    (b2,) = after["blocks"]
    new = []
    for p in passages(b2):
        new.append(dict(p, text=p["text"].replace("trois", "quatre")))
    richtext.edit(0, rects(b2), new, revision=after["revision"], line_height=b2.get("line_height"))
    want = text.replace("trois", "quatre").split()
    words = _words()
    assert [w[4] for w in words] == want
    assert not _overlaps(words, allowed), _overlaps(words, allowed)
    final = [norm(x["text"]) for x in richtext.analyze(0)["blocks"] if norm(x["text"])]
    assert final == [" ".join(want)], final

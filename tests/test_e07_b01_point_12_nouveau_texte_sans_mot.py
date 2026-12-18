"""B01, recipe point 12 (condition 2 of the frame): for a new text that shares no word
with the old one, ``page.get_text(clip=rect)`` of the rectangle of the old block holds
no word of the old text, on every kind of block (titre1, titre2, paragraphe, liste)
and on every editable block of the test PDF files.

An erasing that leaves part of the old text under the new one would fail here.
"""

from __future__ import annotations

import re

import pymupdf
import pytest

from app.engine import document, richtext
from fixtures import e07_pdfs
from test_e07_richtext import edit, norm, open_case, plain

NEW = "Zébu kiwi wapiti yack zoo"
_WORD = re.compile(r"[^\W_]+", re.UNICODE)


def tokens(text: str) -> set:
    return {w.lower() for w in _WORD.findall(richtext.unfold(norm(text)))}


CASES = [(name, i) for name in ("rapport", "colonnes", "alignes", "partielle", "tournee")
         for i in range(len(e07_pdfs.CASES[name]["blocks"]))]


@pytest.mark.parametrize("name,index", CASES, ids=[f"{n}-{i}" for n, i in CASES])
def test_old_rectangle_holds_no_old_word(name, index):
    a = open_case(name)
    b = a["blocks"][index]
    old = tokens(b["text"])
    assert old and not (old & tokens(NEW))  # the new text has no word in common
    rect = pymupdf.Rect(b["rect"])
    edit(b, plain(b, NEW))
    with document.locked() as doc:
        inside = doc[0].get_text(clip=rect)
        whole = doc[0].get_text()
    left = old & tokens(inside)
    assert not left, f"old words still in the old rectangle: {sorted(left)}"
    assert norm(NEW) in norm(whole)
    again = richtext.analyze(0)
    assert again["blocks"][index]["text"] == NEW
    assert len(again["blocks"]) == len(a["blocks"])


def test_every_kind_of_block_is_covered():
    kinds = {e07_pdfs.CASES[n]["blocks"][i][0] for n, i in CASES}
    assert kinds == {"titre1", "titre2", "paragraphe", "liste"}

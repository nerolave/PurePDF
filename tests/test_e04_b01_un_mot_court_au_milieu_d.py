"""B01: every word of every line of every test PDF can be corrected (recipe 6 and 12).

A short word in the middle of an Arial line ("1", ":" or "€" of the amount) could
not be erased: MuPDF moved the rest of the line back and the engine refused the
correction. The category closed here: any word, whatever its place in the line,
its length (a single glyph too), its font (Base 14, whole or partial Arial, form
XObject, rotated page) and the shape of its string in the stream (Tj, TJ with or
without adjustments, character spacing, horizontal scaling: ``shapes_pdf``).
Words are read by PyMuPDF directly, not by the engine.
"""

from __future__ import annotations

import pymupdf
import pytest

from app.engine import document, textedit
from fixtures import e04_pdfs

NEW = "x"

# Shapes of strings the fixtures of CASES do not write: Tj of a literal string,
# several Tj in one text object, TJ with and without adjustments between strings,
# character spacing and horizontal scaling (Base 14 Helvetica, WinAnsi codes).
SHAPES_STREAM = b"""
BT /helv 12 Tf 72 700 Td (Prix : 9 euros net) Tj ET
BT /helv 12 Tf 72 680 Td [(Pri) 20 (x) -30 ( : 9) 15 ( euros)( net)] TJ ET
BT /helv 12 Tf 72 660 Td (A) Tj ( b c) Tj (d) Tj ET
BT /helv 12 Tf 80 Tz 1 Tc 72 640 Td (Ech elle : 7 ok) Tj ET
"""


def shapes_pdf() -> bytes:
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    page.insert_text((72, 100), "Titre", fontsize=12, fontname="helv")
    x = doc.get_new_xref()
    doc.update_object(x, "<<>>")
    doc.update_stream(x, SHAPES_STREAM)
    kind, val = doc.xref_get_key(page.xref, "Contents")
    inner = val.strip()[1:-1] if kind == "array" else val
    doc.xref_set_key(page.xref, "Contents", f"[{inner} {x} 0 R]")
    data = doc.tobytes()
    doc.close()
    return data


BUILDERS = {**{name: (case[0], case[2]) for name, case in e04_pdfs.CASES.items()},
            "shapes": (shapes_pdf, 0)}


def _params():
    out = []
    for name, (build, page_no) in BUILDERS.items():
        doc = pymupdf.open("pdf", build())
        words = doc[page_no].get_text("words")
        doc.close()
        for i, w in enumerate(words):
            out.append(pytest.param(name, page_no, i, w[4], id=f"{name}-{i}-{w[4]}"))
    return out


def _words(page_no: int) -> list:
    with document.locked() as doc:
        return doc[page_no].get_text("words")


@pytest.mark.parametrize("name,page_no,index,word", _params())
def test_every_word_can_be_replaced_and_nothing_else_moves(name, page_no, index, word):
    build = BUILDERS[name][0]
    document.open_bytes(build(), name=f"{name}.pdf")
    before = _words(page_no)
    target = before[index]
    assert target[4] == word
    rect = pymupdf.Rect(target[:4])
    point = [(rect.x0 + rect.x1) / 2, (rect.y0 + rect.y1) / 2]
    textedit.replace(page_no, [point], NEW, document.info()["revision"])
    after = _words(page_no)
    with document.locked() as doc:
        clip = doc[page_no].get_text(clip=rect)
        text = doc[page_no].get_text()
    # condition 2 on this word
    assert word not in clip
    assert [w[4] for w in after].count(word) == [w[4] for w in before].count(word) - 1
    assert NEW in text.split()
    # recipe 12: every other word keeps its text and rectangle (0.1 pt)
    moved = [w[4] for k, w in enumerate(before) if k != index
             and not any(w[4] == v[4] and all(abs(a - b) <= 0.1 for a, b in zip(w[:4], v[:4]))
                         for v in after)]
    assert moved == []

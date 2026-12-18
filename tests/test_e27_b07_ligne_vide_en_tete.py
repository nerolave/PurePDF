"""Step 27, B07: a text that starts with a blank line (a line break first, or spaces then a break)
is written and read back editable, its text intact, in version 1 (one formatting) and in version 2
(two passages).

Defect: the reader checks that the anchor of a key (top left corner of the block) lies within a
line height of the drawing (``_key_rect``); a blank line first draws nothing, so the ink starts
lower and the text the creation accepted was read back not editable (reason ``key_rect``).

Rule: one line more is allowed per blank line the text announces at its start, and no more: a
forged key whose anchor lies farther than those lines stays not editable.
"""

from __future__ import annotations

import json

import pymupdf
import pytest

from app.engine import document, textlayer
from fixtures import e03_pdfs

TEXTS = ["\nabc", "   \nabc", "\n\nabc"]
STYLE = {"font": "helv", "size": 16, "color": "#1e3c8c", "italic": False, "underline": False}


def _open() -> None:
    document.close()
    document.open_bytes(e03_pdfs.pages_pdf(), name="e27b07.pdf")


def _objects():
    with document.locked() as doc:
        return textlayer.objects(doc, 0)


def _body(text: str, version: int) -> dict:
    body = {"page": 0, "x": 120, "y": 200, "text": text, "font": "helv", "size": 16, "color": "#1e3c8c"}
    if version == 2:
        body["runs"] = [{"text": text[:-1], "bold": False, **STYLE}, {"text": text[-1], "bold": True, **STYLE}]
    return body


@pytest.mark.parametrize("version", [1, 2])
@pytest.mark.parametrize("text", TEXTS, ids=["break", "spaces_break", "two_breaks"])
def test_a_text_starting_with_a_blank_line_reads_back_editable(text, version):
    _open()
    textlayer.add(_body(text, version))
    objs = _objects()
    assert len(objs) == 1 and objs[0]["editable"], objs
    s = objs[0]["settings"]
    assert s["text"] == text, s
    assert "".join(p["text"] for p in s["runs"]) == text
    assert len(s["runs"]) == version, s["runs"]


def _forge_anchor(dy: float) -> None:
    """Move the anchor of the one key of page 0 up by ``dy``, the drawing unchanged."""
    with document.locked() as doc:
        xref = next(x for x, _n, r, _b in doc[0].get_xobjects()
                    if r == 0 and doc.xref_get_key(x, textlayer.KEY)[0] == "string")
        data = json.loads(doc.xref_get_key(xref, textlayer.KEY)[1])
        data["y"] -= dy
        doc.xref_set_key(xref, textlayer.KEY, pymupdf.get_pdf_str(json.dumps(data)))


@pytest.mark.parametrize("version", [1, 2])
def test_a_forged_anchor_farther_than_the_blank_lines_announced_stays_not_editable(version):
    _open()
    textlayer.add(_body("\nabc", version))
    # one blank line announced: allowance 16 + 2 + 1.5 * 16 = 42 points above the ink
    _forge_anchor(60)
    objs = _objects()
    assert len(objs) == 1 and not objs[0]["editable"] and objs[0]["reason"] == "key_rect", objs

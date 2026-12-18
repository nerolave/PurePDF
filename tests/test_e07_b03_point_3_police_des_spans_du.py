"""B03, recipe point 3: the spans of the mixed paragraph of the report give bold,
italic and colour on the exact words the fixture wrote so, font and size included.

The fixture writes each piece of ``e07_pdfs.MIXED`` with Times New Roman regular
(``T``), bold (``TB``) or italic (``TI``) at 11 pt; an analysis giving the regular
font to the bold passage would fail here.
"""

from __future__ import annotations

from fixtures import e07_pdfs
from test_e07_richtext import open_case

FONT_OF = {"T": "TimesNewRomanPSMT", "TB": "TimesNewRomanPS-BoldMT", "TI": "TimesNewRomanPS-ItalicMT"}


def _hex(c):
    return "#%02x%02x%02x" % tuple(round(v * 255) for v in c)


def test_mixed_paragraph_spans_font_size_and_styles():
    a = open_case("rapport")
    mixed = a["blocks"][3]
    want = []
    for text, key, color in e07_pdfs.MIXED:
        item = (text, FONT_OF[key], "page:" + FONT_OF[key], 11.0, key == "TB", key == "TI", _hex(color), False)
        if want and want[-1][1:] == item[1:]:  # adjacent pieces of one style read as one span
            want[-1] = (want[-1][0] + text,) + item[1:]
        else:
            want.append(item)
    got = [(s["text"], s["font"], s["font_id"], s["size"], s["bold"], s["italic"], s["color"], s["partial"])
           for s in mixed["lines"][0]["spans"]]
    assert got == want
    for ln in mixed["lines"][1:]:
        assert [(s["font"], s["size"], s["bold"], s["italic"]) for s in ln["spans"]] == [
            ("TimesNewRomanPSMT", 11.0, False, False)]

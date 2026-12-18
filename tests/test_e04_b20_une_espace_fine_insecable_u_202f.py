"""Defect B20 (review of tour 4 of step 04): a narrow no break space is refused in Arial.

French typography puts a narrow no break space (U+202F) before ":" and the euro
sign. Arial draws it with the glyph of the thin space (U+2009). The ``ToUnicode``
table that ``fonts.install`` writes reads each glyph as its lowest code point, so
U+202F reads back as U+2009, and ``fonts._draws`` (then the final reading of
``textedit.replace``) took that for another letter: ``textedit_glyph_missing``.
The same happens to every letter whose glyph the font shares with other code
points (U+037E and ";", U+2215 and U+2044...).

Expected: a letter the font draws is never refused because its glyph is shared.
The text is written, read back as typed or as its compatibility equivalent
(``unicodedata.normalize("NFKC")``), and stays so after saving and reopening;
a plain hyphen still reads back U+002D, never the soft hyphen U+00AD (B17).
"""

from __future__ import annotations

import unicodedata

import pymupdf
import pytest

from app.engine import document, textedit
from fixtures import e04_pdfs

TEXTS = [
    "Total : 5 €",  # narrow no break space (shares the glyph of U+2009)
    "de 2 3",  # thin space
    "Total : 5",  # no break space (shares the glyph of U+0020)
    "5µm",  # micro sign
    "μ=2",  # Greek mu
    "µμ",  # both together
    "Quoi;",  # Greek question mark (shares the glyph of ";")
    "Jean-Pierre",  # B17: the hyphen must stay U+002D
]


def _same(read: str, typed: str) -> bool:
    if read == typed:
        return True
    if typed == "-":
        return False  # never U+00AD for U+002D
    return unicodedata.normalize("NFKC", read) == unicodedata.normalize("NFKC", typed)


def _found(page_text: str, typed: str) -> bool:
    n = len(typed)
    return any(all(_same(r, t) for r, t in zip(page_text[i:i + n], typed))
               for i in range(len(page_text) - n + 1))


@pytest.mark.parametrize("text", TEXTS)
@pytest.mark.parametrize("case", ["base14", "arial_full", "arial_subset", "amount"])
def test_a_letter_of_a_shared_glyph_is_written_and_read_back(case, text, tmp_path):
    data, word, nth = e04_pdfs.CASES[case]
    data = data()
    src = pymupdf.open("pdf", data)
    hits = [w for w in src[0].get_text("words") if w[4] == word]
    assert len(hits) > nth
    r = pymupdf.Rect(hits[nth][:4])

    document.open_bytes(data, name=f"{case}.pdf")
    try:
        textedit.replace(0, [[(r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2]], text,
                         document.info()["revision"])
    except document.DocumentError as exc:
        pytest.fail(f"{case}: {text!r} is refused: {exc.code} {exc.detail}")
    with document.locked() as doc:
        live = doc[0].get_text()
    assert _found(live, text), (case, text, live)
    if "-" in text:  # the typed hyphen itself (neighbour lines of the fixture hold U+00AD)
        assert text in live

    out = tmp_path / "out.pdf"
    document.save(str(out))
    with pymupdf.open(str(out)) as again:
        reread = again[0].get_text()
    assert _found(reread, text), (case, text, reread)
    if "-" in text:
        assert text in reread

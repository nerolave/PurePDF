"""B37, regression of B31, recipe points 9, 13 and 15: the space between two words is
written whatever the font of the passage that carries it.

Defect: in the mixed 11 pt paragraph of the report (Times New Roman of the page, whose
space glyph is not written since it reads U+00A0), the user sets " paragraphe" to a font
of the list (Times, Helvetica, Times New Roman, Arial), then only "paragraphe" to 20 or
28 pt. The passages are "Ce" (page font, 11 pt), " " (list font, 11 pt), "paragraphe"
(list font, larger). The engine decided to widen the gap from the font of the space
passage (which keeps its space glyph) but wrote the space glyph in the font of the word
before it (the page font, which writes none): neither glyph nor wide gap, MuPDF read
"Ceparagraphe" and the write failed with operation_failed ("the new text cannot be read
back"). The reverse arrangement (a word of the list font, a space of the page font) is
covered as well.

Expected: the write passes and the page reads "Ce paragraphe"; or the engine refuses with a
richtext_ code that the page turns into its own French message, never operation_failed.
"""

from __future__ import annotations

import pytest

from app.engine import document, richtext
from app.engine.document import DocumentError
from test_e07_richtext import block, norm, open_case, passages, rects

FONTS = ["tiro", "helv", "win:times.ttf", "win:arial.ttf"]


@pytest.mark.parametrize("size", [20.0, 28.0, 48.0])
@pytest.mark.parametrize("font", FONTS)
@pytest.mark.parametrize("arrangement", ["space_and_word_in_list_font", "first_word_in_list_font"])
def test_a_larger_word_after_a_space_of_another_font_is_written(arrangement, font, size):
    a = open_case("rapport")
    b = block(a, "Ce paragraphe")
    ps = passages(b, underline=False)
    first = ps[0]
    # precondition: the first span of the block starts with the two words, in the page font
    if not (first["text"].startswith("Ce paragraphe ") and first["font"].startswith("page:")):
        raise RuntimeError(f"unexpected first passage {first!r}")
    rest = first["text"][len("Ce paragraphe"):]
    if arrangement == "space_and_word_in_list_font":
        head = [dict(first, text="Ce"), dict(first, text=" ", font=font),
                dict(first, text="paragraphe", font=font, size=size)]
    else:
        head = [dict(first, text="Ce", font=font), dict(first, text=" "),
                dict(first, text="paragraphe", size=size)]
    new = head + [dict(first, text=rest)] + ps[1:]
    try:
        richtext.edit(0, rects(b), new, revision=a["revision"], align=b["align"],
                      line_height=b.get("line_height"))
    except DocumentError as exc:
        assert exc.code.startswith("richtext_"), f"{exc.code}: {exc.detail}"
        return
    with document.locked() as doc:
        text = norm(doc[0].get_text())
    assert "Ce paragraphe" in text, text[:200]

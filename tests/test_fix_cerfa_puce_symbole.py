"""A line that starts with a glyph of a symbol font is a list item (fix of 2026-12-06).

Seen by the human on a cerfa: the boxes « ☐ » of its list are Wingdings glyphs without Unicode
(U+F0A1, private use). The analysis merged the paragraph above them with the list, and the
whole block was refused as unreadable: a click on the first paragraph changed nothing.
"""

from types import SimpleNamespace

from app.engine import richtext


def _line(text):
    return SimpleNamespace(text=text)


def test_a_private_use_glyph_then_a_space_marks_an_item():
    assert richtext._is_item(_line(" Association loi 1901"))
    assert richtext._is_item(_line(""))
    assert not richtext._is_item(_line("Association"))
    assert not richtext._is_item(_line("Œuvre ou organisme d'intérêt général"))


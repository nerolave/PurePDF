"""Step 65, point 15 (47 B15): the title of the window takes out every invisible format character.

Before the fix, ``window_title`` kept U+206A to U+206F, U+FFF9 to U+FFFB, the tags U+E0001 to
U+E007F, U+180E and the Hangul fillers, although its docstring says invisible characters are taken
out. Expected: the whole category is closed, every character of the Unicode category Cf (format),
Cc (control), Cs (lone surrogate), Zl and Zp (line and paragraph separators), plus the Hangul
fillers (U+115F, U+1160, U+3164, U+FFA0), each one taken out as a space and the spaces folded.
"""

from __future__ import annotations

import sys
import unicodedata

from app import window
from app.window import TITLE

HANGUL_FILLERS = (0x115F, 0x1160, 0x3164, 0xFFA0)


def _invisible() -> list[str]:
    found = [chr(c) for c in range(sys.maxunicode + 1)
             if unicodedata.category(chr(c)) in ("Cc", "Cf", "Cs", "Zl", "Zp")]
    return found + [chr(c) for c in HANGUL_FILLERS]


def test_the_cases_of_the_report_are_taken_out():
    for code in (0x206A, 0x206F, 0xFFF9, 0xFFFB, 0xE0041, 0x180E, 0x3164, 0x115F):
        assert window.window_title("a" + chr(code) + "b.pdf", True) == f"a b.pdf (modifié) : {TITLE}", hex(code)


def test_every_invisible_format_character_is_taken_out():
    kept = [hex(ord(c)) for c in _invisible() if window.window_title("a" + c + "b.pdf") != f"a b.pdf : {TITLE}"]
    assert kept == []


def test_visible_letters_stay():
    assert window.window_title("été ü 中文 ﻼ.pdf") == f"été ü 中文 ﻼ.pdf : {TITLE}"

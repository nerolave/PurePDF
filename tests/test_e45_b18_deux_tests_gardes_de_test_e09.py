"""Step 45, defect B18: the two guarded colour tests of step 09 fell on richtext.js.

The palette of « Surligné » (its pop-up, its swatches and the mark of the chosen tint) wrote its
interface colours in the script. They now go through variables of app.css defined for both
themes, with no colour written as a fallback; the four tints written into the PDF stay data, the
one named exception of test_e09_interface.py.

The two guarded tests are called here, not copied, so that a replay of this defect replays them.
"""

from __future__ import annotations

import re
from pathlib import Path

import test_e09_interface as e09

STATIC = Path(__file__).resolve().parents[1] / "app" / "static"


def _theme_block(css: str, theme: str) -> str:
    return re.search(r"\.app\[data-theme=" + theme + r"\]\{([^{}]*)\}", css).group(1)


def test_marks_of_the_text_tools_are_variables():
    e09.test_marks_of_the_text_tools_are_variables()


def test_tool_scripts_write_no_colour_outside_the_named_exceptions():
    e09.test_tool_scripts_write_no_colour_outside_the_named_exceptions()


def test_palette_of_the_highlight_reads_variables_of_both_themes():
    source = (STATIC / "richtext.js").read_text(encoding="utf-8")
    css = (STATIC / "app.css").read_text(encoding="utf-8")
    rules = source[source.index(".e45-mark {"):source.index("document.head.appendChild(style)")]
    # no variable of the palette keeps a written fallback colour
    assert not re.search(r"var\(--[\w-]+\s*,\s*(#|rgba?\()", rules), rules
    assert not e09._COLOUR.search(rules), rules
    # the text of the mark stays black on its light tint, in both themes
    assert re.search(r"\.e45-mark \{[^}]*color: var\(--doc-ink\)", rules)
    assert re.search(r"--doc-ink\s*:\s*#000\b", css)
    # the shadow of the pop-up is a variable defined in the light and the dark theme
    assert "var(--swatch-pop-shadow)" in rules
    for theme in ("clair", "sombre"):
        assert re.search(r"--swatch-pop-shadow\s*:", _theme_block(css, theme)), theme
    # the four tints written into the PDF stay the one named exception
    assert ("richtext.js", 'const HIGHLIGHTS = [["Jaune", "#fff176"]') in e09.COLOUR_EXCEPTIONS

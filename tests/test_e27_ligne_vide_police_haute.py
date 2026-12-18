"""Step 27, retest of B07: a text of one formatting (no bold, italic, underline, alignment or line
height, the plain writer of step 03) that starts with blank lines, in a font of the list whose
line is taller than 1.5 times its size, is read back not editable.

Defect: ``_key_rect`` allows the anchor one line of ``1.5 * size`` per blank line the text
starts with; the plain writer (``overlay.insert_text``) steps a line by ``ascender - descender``
of the font, more than 1.5 for fonts of Windows such as Sans Serif Collection (2.65), Javanese
Text (2.27), Myanmar Text (1.9), Segoe Print (1.74), Dubai (1.69) or MV Boli (1.61). The text the
creation accepted is listed ``editable: False`` with the reason ``key_rect``: no longer blue, it
can be neither reopened, nor moved, nor deleted with the tool « Texte ».

Expected: a text the creation accepts reads back editable whatever the font of the list and the
number of blank lines it starts with (recette 27, point 6: a key fails only the checks of the
creation).
"""

from __future__ import annotations

import pytest

from app.engine import document, overlay, textlayer
from fixtures import e03_pdfs


class PreconditionError(Exception):
    """The decor of the test is missing (not the defect)."""


def _tall_font() -> dict:
    """The font of the list whose line (ascender - descender) is the tallest, writing « abc »."""
    fonts = [f for f in overlay.list_fonts() if not overlay.unsupported_chars("abc", f)]
    tall = max(fonts, key=lambda f: f["ascender"] - f["descender"])
    if tall["ascender"] - tall["descender"] <= 1.8:
        raise PreconditionError(f"no font of the list has a line taller than 1.8 its size: {tall['name']}")
    return tall


@pytest.mark.parametrize("blank", [3, 10])
def test_a_plain_text_starting_with_blank_lines_in_a_tall_font_reads_back_editable(blank):
    font = _tall_font()
    document.close()
    document.open_bytes(e03_pdfs.pages_pdf(), name="e27_tall.pdf")
    text = "\n" * blank + "abc"
    made = textlayer.add({"page": 0, "x": 100, "y": 100, "text": text, "font": font["id"], "size": 14,
                          "color": "#000000", "bold": False, "italic": False, "underline": False})
    with document.locked() as doc:
        objs = textlayer.objects(doc, 0)
    if len(objs) != 1:
        raise PreconditionError(f"one text of the editor expected on the page, {len(objs)} listed")
    assert objs[0]["editable"] and objs[0]["id"] == made["id"], (font["name"], objs[0])
    assert objs[0]["settings"]["text"] == text

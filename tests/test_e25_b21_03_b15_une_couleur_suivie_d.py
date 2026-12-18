"""Step 25, B21 (03/B15): a colour followed by a line break (« #000000\\n ») is accepted.

Defect: POST /api/overlay/text with "color": "#000000\\n" answers 200 and writes
the text in black: the expression ``_COLOR`` of ``app/engine/overlay.py`` ends
with ``$``, which also matches before a final line break; the same expression
checks the colour of « Modifier le paragraphe » (``app/engine/richtext.py``).

Expected (property 5 of step 03): a malformed colour is refused (``bad_color``,
``richtext_bad_color``), nothing written. Category closed: one rule for every
colour of both modules, the whole string is exactly « # » and six hexadecimal
digits, no character before or after (line break, space, tab).
"""

from __future__ import annotations

import pytest

from app.engine import document, overlay, richtext
from app.engine.document import DocumentError
from app.routes import overlay as routes
from fixtures import e03_pdfs

MALFORMED = ["#000000\n", "#000000\r\n", "#000000 ", "\n#000000", "#000000\t", "#0000000"]


def _text(color: str) -> dict:
    return {"page": 0, "x": 80, "y": 500, "text": "Nom", "font": "helv", "size": 18, "color": color}


@pytest.mark.parametrize("color", MALFORMED)
def test_a_colour_with_a_character_more_is_refused_by_the_text_route(color):
    document.open_bytes(e03_pdfs.pages_pdf(), name="e25.pdf", discard=True)
    before = document.info()["revision"]
    with pytest.raises(DocumentError) as err:
        routes.add_text(_text(color))
    assert err.value.code == "bad_color"
    assert document.info()["revision"] == before  # nothing written


@pytest.mark.parametrize("color", MALFORMED)
def test_the_same_rule_holds_for_the_paragraph_colour(color):
    with pytest.raises(DocumentError) as err:
        richtext._check_color(color)
    assert err.value.code == "richtext_bad_color"


def test_a_well_formed_colour_is_still_taken():
    assert overlay._color("#C81E1E") == pytest.approx((200 / 255, 30 / 255, 30 / 255))
    assert richtext._check_color("#C81E1E") == "#c81e1e"

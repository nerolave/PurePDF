"""Step 25, B73: the text laid by the tool « Texte » in Hebrew or Arabic is written backwards.

Defect: POST /api/overlay/text with « שלום » or « مرحبا » in a font of Windows that has
those letters (Arial) answers 200 and writes the letters left to right, unshaped: the
page reads the word backwards. « Corriger le texte » refuses such a text since B29
(``textedit.right_to_left``).

Expected: the same rule in the tool « Texte » (and the typed name of « Signature »,
written by the same function): a text holding a right-to-left letter is refused with
the code ``right_to_left`` (the codes of /api/overlay/ carry no prefix), nothing is
written, the document unchanged byte for byte; overlay.js says why in French. A latin
text with accents is still written.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from app.engine import document, overlay
from app.engine.document import DocumentError
from app.routes import overlay as routes
from fixtures import e03_pdfs

ROOT = Path(__file__).resolve().parents[1]
TEXTS = ["שלום", "مرحبا", "Facture שלום"]
FONTS = ["win:arial.ttf", "helv"]


def _body(text: str, font: str) -> dict:
    return {"page": 0, "x": 80, "y": 500, "text": text, "font": font, "size": 18,
            "color": "#000000"}


def _state() -> tuple:
    info = document.info()
    with document.locked() as doc:
        # no_new_id: MuPDF renews the second /ID of the trailer at every write (B33)
        return info["revision"], info["modified"], doc.tobytes(no_new_id=True)


def _refused(route, body: dict) -> None:
    document.open_bytes(e03_pdfs.pages_pdf(), name="e25.pdf", discard=True)
    before = _state()
    with pytest.raises(DocumentError) as err:
        route(body)
    assert err.value.code == "right_to_left", (err.value.code, err.value.detail)
    assert _state() == before


@pytest.mark.parametrize("font", FONTS)
@pytest.mark.parametrize("text", TEXTS)
def test_the_text_tool_refuses_a_right_to_left_text(text, font):
    _refused(routes.add_text, _body(text, font))


@pytest.mark.parametrize("text", TEXTS)
def test_the_typed_signature_refuses_a_right_to_left_name(text):
    fonts = overlay.handwriting_fonts()
    if not fonts:
        raise RuntimeError("no handwriting font installed on this PC")
    _refused(routes.add_signature_text, _body(text, fonts[0]["id"]))


def test_a_latin_text_with_accents_is_still_written():
    document.open_bytes(e03_pdfs.pages_pdf(), name="e25.pdf", discard=True)
    routes.add_text(_body("Élève", "win:arial.ttf"))
    with document.locked() as doc:
        assert "Élève" in doc[0].get_text()


def test_overlay_js_says_why_in_french():
    source = (ROOT / "app" / "static" / "overlay.js").read_text(encoding="utf-8")
    start = source.index("const MESSAGES = {")
    block = source[start:source.index("};", start)]
    line = next((ln for ln in block.splitlines() if ln.strip().startswith("right_to_left:")), None)
    assert line is not None, "no message for right_to_left in overlay.js"
    assert "droite à gauche" in line

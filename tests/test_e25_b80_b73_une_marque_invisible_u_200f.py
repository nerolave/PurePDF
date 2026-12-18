"""Step 25, B80 (regression of B73): an invisible mark U+200F in a latin text is refused by the
tool « Texte » as right-to-left letters (Hebrew, Arabic) that the user cannot see.

Defect: ``overlay.check_text`` asks ``textedit.right_to_left`` before any check of invisible
characters, and U+200F (RIGHT-TO-LEFT MARK) has the bidi class R: « Facture » followed by
U+200F is refused with « Les écritures de droite à gauche (hébreu, arabe) ne sont pas prises en
charge : retirez ces lettres. », on a text all latin to the eye. Beside it, U+200E, U+202E and
U+200B (format characters, category Cf) are accepted and written in a font that has them
(Arial).

Expected, the rule of « Corriger le texte » (``textedit.check_text``) and of B46, B49: an
invisible mark is refused as such, with the same code ``textedit_control_char``, before the
check of right-to-left letters; nothing is written, the document unchanged byte for byte;
overlay.js names it in French. A Hebrew text still gets ``right_to_left``, a text on two lines
is still written. The typed name of « Signature » goes through the same check.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from app.engine import document, overlay, textedit
from app.engine.document import DocumentError
from app.routes import overlay as routes
from fixtures import e03_pdfs

ROOT = Path(__file__).resolve().parents[1]
MARKS = ["\u200f", "\u200e", "\u202e", "\u200b"]
FONTS = ["win:arial.ttf", "helv"]


def _body(text: str, font: str) -> dict:
    return {"page": 0, "x": 80, "y": 500, "text": text, "font": font, "size": 18,
            "color": "#000000"}


def _state() -> tuple:
    info = document.info()
    with document.locked() as doc:
        # no_new_id: MuPDF renews the second /ID of the trailer at every write (B33)
        return info["revision"], info["modified"], doc.tobytes(no_new_id=True)


def _open() -> None:
    document.open_bytes(e03_pdfs.pages_pdf(), name="e25.pdf", discard=True)
    if not any(f["id"] == "win:arial.ttf" for f in overlay.list_fonts()):
        raise RuntimeError("Arial is not installed on this PC")


def _code(route, body: dict) -> str:
    _open()
    before = _state()
    with pytest.raises(DocumentError) as err:
        route(body)
    assert _state() == before, "the document changed on a refusal"
    return err.value.code


@pytest.mark.parametrize("font", FONTS)
@pytest.mark.parametrize("mark", MARKS, ids=lambda m: f"U+{ord(m):04X}")
def test_an_invisible_mark_is_refused_as_in_correct_the_text(mark, font):
    text = "Facture" + mark
    with pytest.raises(DocumentError) as err:
        textedit.check_text(text)
    expected = err.value.code
    if expected != "textedit_control_char":
        raise RuntimeError(f"« Corriger le texte » answers {expected} on U+{ord(mark):04X}")
    assert _code(routes.add_text, _body(text, font)) == expected


@pytest.mark.parametrize("mark", MARKS, ids=lambda m: f"U+{ord(m):04X}")
def test_the_typed_signature_refuses_an_invisible_mark(mark):
    fonts = overlay.handwriting_fonts()
    if not fonts:
        raise RuntimeError("no handwriting font installed on this PC")
    assert _code(routes.add_signature_text, _body("Jean" + mark, fonts[0]["id"])) == "textedit_control_char"


def test_the_invisible_mark_is_checked_before_right_to_left_letters():
    assert _code(routes.add_text, _body("שלום\u200f", "win:arial.ttf")) == "textedit_control_char"


def test_a_hebrew_text_still_gets_the_right_to_left_refusal():
    assert _code(routes.add_text, _body("Facture שלום", "win:arial.ttf")) == "right_to_left"


def test_a_text_on_two_lines_is_still_written():
    _open()
    routes.add_text(_body("Élève\nFacture", "win:arial.ttf"))
    with document.locked() as doc:
        text = doc[0].get_text()
    assert "Élève" in text and "Facture" in text


def test_overlay_js_names_the_invisible_character_in_french():
    source = (ROOT / "app" / "static" / "overlay.js").read_text(encoding="utf-8")
    start = source.index("const MESSAGES = {")
    block = source[start:source.index("};", start)]
    line = next((ln for ln in block.splitlines() if ln.strip().startswith("textedit_control_char:")), None)
    assert line is not None, "no message for textedit_control_char in overlay.js"
    assert "caractère invisible" in line and "retirez-le" in line
    assert "retour à la ligne" not in line, "the tool « Texte » writes a text on several lines"

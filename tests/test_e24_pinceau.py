"""Step 24, recipe points 13 and 14: the engine writes a block whose passages carry a font
copied on another page of the same document (the format painter of the page), without
any interface.

* a passage in a font of the other page is written in that very font (read back by
  ``richtext.analyze``), even when both pages call their first font ``F1``;
* a variant the document does not hold is written by the replacement font of step 04,
  and the substitution is reported;
* the alignment and the line height asked are read back by the analysis; one passage of
  each style (bold, italic, underline, colour, size) is read back as asked;
* a font of another document is refused (``richtext_unknown_font``);
* the page the font comes from is not changed.

Before step 24 every ``page:`` font absent from the page written was refused.
"""

from __future__ import annotations

import pymupdf
import pytest

from app.engine import document, richtext
from app.engine.document import DocumentError
from fixtures import e24_pdfs

TIMES = "page:TimesNewRomanPSMT"
TIMES_BOLD = "page:TimesNewRomanPS-BoldMT"
TIMES_ITALIC = "page:TimesNewRomanPS-ItalicMT"


def norm(s: str) -> str:
    return " ".join(s.replace("\xa0", " ").split())


def open_doc() -> None:
    document.open_bytes(e24_pdfs.build(), name="pinceau.pdf")


def target(page_no: int = 1, start: str = "Le paragraphe cible") -> dict:
    return next(b for b in richtext.analyze(page_no)["blocks"] if b["text"].startswith(start))


def passage(text, font="page:ArialMT", size=11.0, bold=False, italic=False, underline=False, color="#000000"):
    return {"text": text, "font": font, "size": size, "bold": bold, "italic": italic,
            "underline": underline, "color": color}


def write(block: dict, passages: list, page_no: int = 1, **kw) -> dict:
    kw.setdefault("revision", document.info()["revision"])
    return richtext.edit(page_no, [ln["rect"] for ln in block["lines"]], passages, **kw)


def spans(page_no: int) -> list:
    return [s for b in richtext.analyze(page_no)["blocks"] for ln in b["lines"] for s in ln["spans"]]


def span_of(page_no: int, text: str) -> dict:
    found = [s for s in spans(page_no) if text in norm(s["text"])]
    assert found, f"no span holds {text!r}: {[s['text'] for s in spans(page_no)]}"
    return found[0]


def source_page_state() -> tuple:
    with document.locked() as doc:
        page = doc[0]
        return (page.read_contents(), doc.xref_object(page.xref), page.get_fonts(full=True),
                page.get_text("rawdict"))


def test_font_of_another_page_written_as_such_with_each_style_alignment_and_line_height():
    open_doc()
    before = source_page_state()
    b = target()
    assert b["align"] == "centre" and abs(b["line_height"] - 1.6) < 0.05
    result = write(b, [
        passage("Le paragraphe "),
        passage("cible", TIMES),
        passage(" de la page deux "),
        passage("reçoit", TIMES_BOLD, 14.0, bold=True, color="#cc1a1a"),
        passage(" la mise en forme "),
        passage("copiée", TIMES_ITALIC, italic=True),
        passage(" sur la page un, "),
        passage("mot", TIMES, underline=True, color="#1a33b3"),
        passage(" par mot."),
    ], align="gauche", line_height=1.2)
    assert result["substitutions"] == []
    # each passage reads back with its font of page 1, never the Arial that page 2 calls F1
    assert span_of(1, "cible")["font"] == "TimesNewRomanPSMT"
    bold = span_of(1, "reçoit")
    assert (bold["font"], bold["size"], bold["bold"], bold["italic"], bold["color"]) == (
        "TimesNewRomanPS-BoldMT", 14.0, True, False, "#cc1a1a")
    italic = span_of(1, "copiée")
    assert (italic["font"], italic["italic"], italic["bold"]) == ("TimesNewRomanPS-ItalicMT", True, False)
    blue = span_of(1, "mot")
    assert (blue["font"], blue["color"]) == ("TimesNewRomanPSMT", "#1a33b3")
    assert span_of(1, "de la page deux")["font"] == "ArialMT"
    # alignment and line height of the block read back
    again = target()
    assert again["align"] == "gauche"
    assert abs(again["line_height"] - 1.2) < 0.06, again["line_height"]
    assert norm(again["text"]) == ("Le paragraphe cible de la page deux reçoit la mise en forme copiée "
                                   "sur la page un, mot par mot.")
    # the underline: a line under the passage "mot" only
    with document.locked() as doc:
        page = doc[1]
        words = [w for w in page.get_text("words") if w[4].startswith("mot")]
        under = [d for d in page.get_drawings() if d["rect"].height < 2 and d["rect"].width > 3]
    first = pymupdf.Rect(words[0][:4])
    assert any(abs(d["rect"].x0 - first.x0) < 1.5 and abs(d["rect"].x1 - first.x1) < 1.5
               and first.y1 - 4 < d["rect"].y0 < first.y1 + 3 for d in under), (first, [d["rect"] for d in under])
    assert len(under) == 1
    # the page the fonts come from is not changed
    assert source_page_state() == before


def test_variant_missing_from_the_document_is_written_by_the_replacement_and_reported():
    open_doc()
    before = source_page_state()
    b = target()
    result = write(b, [passage("Le paragraphe "), passage("cible", TIMES, bold=True, italic=True),
                       passage(" de la page deux reçoit la mise en forme copiée sur la page un, mot par mot.")])
    assert [s["original"] for s in result["substitutions"]] == ["TimesNewRomanPSMT"]
    written = span_of(1, "cible")
    assert written["bold"] and written["italic"]
    assert written["font"] not in ("ArialMT", "TimesNewRomanPSMT")
    assert source_page_state() == before


def test_bold_variant_taken_from_the_family_on_the_other_page():
    open_doc()
    b = target()
    result = write(b, [passage("Le paragraphe "), passage("cible", TIMES, bold=True),
                       passage(" de la page deux reçoit la mise en forme copiée sur la page un, mot par mot.")])
    assert result["substitutions"] == []
    written = span_of(1, "cible")
    assert (written["font"], written["bold"]) == ("TimesNewRomanPS-BoldMT", True)


def test_font_of_another_document_is_refused():
    document.open_bytes(e24_pdfs.other_document(), name="autre.pdf")
    courier = richtext.analyze(0)["fonts"][0]["id"]
    assert "Courier" in courier
    open_doc()
    b = target()
    with document.locked() as doc:
        contents = doc[1].read_contents()
    with pytest.raises(DocumentError) as err:
        write(b, [passage("Le paragraphe "), passage("cible", courier),
                  passage(" de la page deux reçoit la mise en forme copiée sur la page un, mot par mot.")])
    assert err.value.code == "richtext_unknown_font"
    with document.locked() as doc:
        assert doc[1].read_contents() == contents


def test_two_writes_on_one_page_with_fonts_of_the_other_page():
    """A second block written with the font already brought by the first keeps it."""
    open_doc()
    write(target(), [passage("Le paragraphe "), passage("cible", TIMES),
                     passage(" de la page deux reçoit la mise en forme copiée sur la page un, mot par mot.")])
    second = target(1, "Un second bloc")
    write(second, [passage("Un "), passage("second", TIMES), passage(" bloc de la page deux, plus bas, "),
                   passage("pour", TIMES_BOLD, bold=True), passage(" un pinceau gardé.")])
    assert span_of(1, "cible")["font"] == "TimesNewRomanPSMT"
    assert span_of(1, "second")["font"] == "TimesNewRomanPSMT"
    assert span_of(1, "pour")["font"] == "TimesNewRomanPS-BoldMT"
    assert span_of(1, "pinceau")["font"] == "ArialMT"

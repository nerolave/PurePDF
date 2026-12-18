"""Step 51, security pass t7: « Marquer la sélection » then « Appliquer » erases letters of the
line below the occurrence, which the mark does not cover.

Defect: « Chercher et masquer » gives each occurrence the rectangle of its words as
``get_text("words")`` reads them, the full glyph box of the font (for Helvetica and Times,
from about 1.07 size above the baseline to 0.3 size below). With an ordinary line spacing
(1.15 or 1.2 times the size), that box reaches into the glyph boxes of the next line, though
not into their ink. MuPDF takes a character whose box, shrunk by a tenth, overlaps the zone:
« Appliquer les caviardages » then erases the letters of the next line under the occurrence
(here « EONE KEEPL » of « KEEPLINEONE KEEPLINETWO »), while the mark, and the black
rectangle left, cover none of their ink. The saved file loses visible text nobody marked.

Expected (property 3 of the pass, recipe point 6): what a mark shows covered is what is
erased; the line below keeps every letter.
"""

from __future__ import annotations

import pymupdf
import pytest

from app.engine import document, structure

SECRET = "SECRETXQZ"
NEXT_LINE = "KEEPLINEONE KEEPLINETWO"
SIZE = 11


def _pdf(fontname: str, lines: list[str], spacing: float) -> bytes:
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    page.insert_text((72, 300), "\n".join(lines), fontsize=SIZE, fontname=fontname, lineheight=spacing)
    data = doc.tobytes()
    doc.close()
    return data


@pytest.mark.parametrize("fontname", ("helv", "tiro"))
@pytest.mark.parametrize("spacing", (1.15, 1.2))
def test_applying_a_found_occurrence_keeps_every_letter_of_the_line_below(fontname, spacing, tmp_path):
    document.open_bytes(_pdf(fontname, [f"Titulaire : {SECRET} Dupont", NEXT_LINE], spacing),
                        name="two_lines.pdf", discard=True)
    with document.locked() as doc:
        assert NEXT_LINE in doc[0].get_text() and SECRET in doc[0].get_text()
    found = structure.find([], SECRET)
    [occurrence] = found["occurrences"]
    [zone] = [pymupdf.Rect(r) for r in occurrence["rects"]]

    # precondition, read apart: the zone covers no ink of the line below (that line drawn
    # alone at the same place renders white inside the zone)
    alone = pymupdf.open(stream=_pdf(fontname, ["", NEXT_LINE], spacing))
    try:
        pix = alone[0].get_pixmap(clip=zone, dpi=288, colorspace=pymupdf.csGRAY)
        assert min(pix.samples) > 200, "the zone covers ink of the next line: no defect to show"
    finally:
        alone.close()

    structure.add_marks([{"page": 0, "rects": occurrence["rects"]}], found["revision"], "selection")
    structure.apply_redactions(None, document.info()["revision"])
    path = tmp_path / "out.pdf"
    document.save(str(path))
    out = pymupdf.open(path)
    try:
        text = out[0].get_text()
    finally:
        out.close()
    assert SECRET not in text
    assert NEXT_LINE in text, (
        f"the line below the occurrence lost letters the mark does not cover ({fontname}, "
        f"spacing {spacing}): {text!r}")


def _apply_and_read(occurrence: dict, revision, tmp_path) -> str:
    structure.add_marks([{"page": 0, "rects": occurrence["rects"]}], revision, "selection")
    structure.apply_redactions(None, document.info()["revision"])
    path = tmp_path / "out.pdf"
    document.save(str(path))
    out = pymupdf.open(path)
    try:
        return out[0].get_text()
    finally:
        out.close()


def _letters(page: pymupdf.Page) -> list[tuple[str, pymupdf.Rect]]:
    return [(ch["c"], pymupdf.Rect(ch["bbox"]))
            for block in page.get_text("rawdict")["blocks"] for line in block.get("lines", [])
            for span in line["spans"] for ch in span["chars"] if not ch["c"].isspace()]


@pytest.mark.parametrize(("fontname", "spacing"), (
    ("helv", 1.15), ("helv", 1.2), ("tiro", 1.15), ("tiro", 1.2),
    ("cour", 1.0), ("cour", 1.15), ("cour", 1.2)))
def test_a_found_occurrence_on_two_lines_takes_each_of_its_letters_and_no_other(
        fontname, spacing, tmp_path):
    """The occurrence ends a middle line and goes on at the start of the next one: every
    letter of it goes (each one under its zone by the rule MuPDF takes a character with,
    precondition read apart, then absent from the saved file), and every other letter of
    the page stays, the lines above and below included (Courier too, lines set tight at
    1.0 times the size). Helvetica and Times at 1.0 are left out: there the shrunk boxes
    of two lines overlap, no rectangle takes the one without the other, and the
    occurrence goes whole."""
    lines = ["ABOVELINEONE ABOVELINETWO", f"Nom : Jean {SECRET}", "MORESECRET suite",
             "BELOWLINEONE BELOWLINETWO"]
    document.open_bytes(_pdf(fontname, lines, spacing), name="four_lines.pdf", discard=True)
    found = structure.find([], f"{SECRET} MORESECRET")
    [occurrence] = found["occurrences"]
    zones = [pymupdf.Rect(r) for r in occurrence["rects"]]
    assert len(zones) == 2

    # precondition, read apart: the letters whose centre lies in a zone are the occurrence,
    # and each of them is taken by that zone (box shrunk by a tenth overlaps it)
    with document.locked() as doc:
        letters = _letters(doc[0])
    mine = [(c, b) for c, b in letters
            if any(z.contains(pymupdf.Point((b.x0 + b.x1) / 2, (b.y0 + b.y1) / 2)) for z in zones)]
    assert "".join(c for c, _ in mine) == SECRET + "MORESECRET"
    for c, b in mine:
        assert any(structure._covered(b, z) for z in zones), f"letter {c!r} not under its zone"

    text = _apply_and_read(occurrence, found["revision"], tmp_path)
    kept = "".join(text.split())
    expected = "".join("".join(lines).replace(SECRET, "").replace("MORESECRET", "").split())
    assert kept == expected, (
        f"the letters left are not the page less the occurrence ({fontname}, spacing "
        f"{spacing}): {text!r}")

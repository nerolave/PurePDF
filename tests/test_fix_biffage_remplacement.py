"""The replacement of a value on a scan looks like the text around it.

On a scanned statement the name of the client, in Courier, came back in a grey Helvetica of
another size, three points too low, and the top of the line under an address was erased. The box the
recognition gives is the one of the line, not of the letters; here it is given as wrong as it was."""

from __future__ import annotations

import numpy as np
import pymupdf
import pytest

from app.engine import biffage as b
from app.engine import biffage_copie as copie
from app.engine import biffage_encre as encre


class _Name:
    genre = "nom"


def sheet(rows: list[tuple], dpi: int = 150) -> pymupdf.Document:
    """A page that is only a picture of ``rows``: (x, baseline, text, font, size)."""
    with pymupdf.open() as doc:
        page = doc.new_page(width=400, height=200)
        for x, y, text, font, size in rows:
            page.insert_text((x, y), text, fontname=font, fontsize=size)
        pix = page.get_pixmap(dpi=dpi)
    out = pymupdf.open()
    out.new_page(width=400, height=200).insert_image((0, 0, 400, 200), pixmap=pix)
    return out


def line(x: float, y: float, text: str, font: str, size: float, over: float = 0.75, under: float = 0.05) -> b.Line:
    """The line as the recognition gives it, its box from ``over`` to ``under`` sizes round the baseline."""
    face, boxes, at = pymupdf.Font(font), [], x
    for c in text:
        wide = face.glyph_advance(ord(c)) * size
        boxes.append((at, y - over * size, at + wide, y + under * size))
        at += wide
    return b.Line(text, boxes, 0, True)


def written(doc: pymupdf.Document) -> dict:
    return {s["text"].strip(): s for block in doc[0].get_text("dict")["blocks"] for li in block.get("lines", ())
            for s in li["spans"] if s["text"].strip() and s["alpha"]}


def piece(li: b.Line, n: int, old: str, new: str) -> tuple:
    start = li.text.index(old)
    return (n, start, start + len(old), new, _Name)


@pytest.mark.parametrize("font, family, bold, dpi", [
    ("cour", "Courier", False, 150), ("cour", "Courier", False, 300), ("cobo", "Courier", True, 150),
    ("helv", "Arial", False, 150), ("helv", "Arial", False, 300), ("hebo", "Arial", True, 150),
    ("tiro", "Times", False, 300), ("tibo", "Times", True, 300)])
def test_the_replacement_has_the_font_the_size_and_the_baseline_of_the_line(font, family, bold, dpi):
    row = (40, 100, "MADAME CLAIRE VERNOLLE HABITANTE", font, 10)
    li = line(*row, under=0.45)                          # as low as the box of the statement was
    out = copie.image_page(sheet([row], dpi)[0], [li], [piece(li, 0, "VERNOLLE", "MODELE")], [], [])
    span = written(out)["MODELE"]
    assert family in span["font"] and ("Bold" in span["font"]) == bold, span["font"]
    assert span["size"] == pytest.approx(10, rel=0.1)
    assert span["origin"][1] == pytest.approx(100, abs=0.6)
    assert span["origin"][0] == pytest.approx(li.boxes[14][0], abs=1)
    assert max(pymupdf.sRGB_to_rgb(span["color"])) < 60


def test_the_lines_over_and_under_a_value_keep_all_their_ink():
    rows = [(40, 93.6, "aux grandes agences et aux petites", "helv", 6),
            (40, 100, "Siege social : 9 avenue Tilleul 75012", "helv", 6),
            (40, 106.4, "Identifiant unique FR000000 (MODELE)", "helv", 6)]
    lines = [line(*r, over=0.9, under=0.3) for r in rows]
    source = sheet(rows, 200)
    out = copie.image_page(source[0], lines, [piece(lines[1], 1, "9 avenue Tilleul", "3 rue du Modele")], [], [])
    clip = pymupdf.Rect(40, 102, 200, 110)
    before, after = (np.frombuffer(d[0].get_pixmap(dpi=200, clip=clip, colorspace=pymupdf.csGRAY).samples, np.uint8)
                     .astype(int) for d in (source, out))
    assert np.abs(before - after).max() < 60             # the JPEG alone
    start = lines[1].text.index("9 avenue Tilleul")
    value = lines[1].boxes[start:start + len("9 avenue Tilleul")]
    clip = pymupdf.Rect(value[0][0], 95.4, value[-1][2] - 0.5, 100.5)      # nothing is left under the new address
    out[0].add_redact_annot(out[0].rect)
    out[0].apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_NONE)
    left = np.frombuffer(out[0].get_pixmap(dpi=200, clip=clip, colorspace=pymupdf.csGRAY).samples, np.uint8)
    assert left.min() > 150


def test_nothing_is_left_round_a_blurred_value():
    """The line over it is far enough: the grey round the letters goes with them."""
    rows = [(40, 88, "Agence principale", "helv", 10), (40, 100, "CLAIRE VERNOLLE", "helv", 10)]
    lines = [line(*r, under=0.3) for r in rows]
    small = pymupdf.Pixmap(sheet(rows, 75), sheet(rows, 75)[0].get_images()[0][0])
    source = pymupdf.open()
    source.new_page(width=400, height=200).insert_image((0, 0, 400, 200), pixmap=pymupdf.Pixmap(small, 834, 417))
    out = copie.image_page(source[0], lines, [piece(lines[1], 1, "CLAIRE VERNOLLE", "")], [], [])
    clip = pymupdf.Rect(38, 91.2, 150, 104)
    left = np.frombuffer(out[0].get_pixmap(dpi=150, clip=clip, colorspace=pymupdf.csGRAY).samples, np.uint8)
    assert left.min() > 235


def test_a_box_over_two_lines_goes_whole():
    ink = np.zeros((40, 30), dtype=bool)
    ink[5:15, 3:27] = ink[22:32, 3:27] = True
    assert encre.band(ink, 3, 34) is None
    assert encre.band(ink, 3, 18) == (5, 15, 0, 22)


def test_the_room_of_a_value_read_in_two_parts_is_not_the_one_of_its_number():
    """« 20 » and « RUE TULIPE », two lines for the recognition, that also read the words upside down."""
    row = [(40, 100, "20", "cour", 10), (58, 100, "RUE TULIPE", "cour", 10)]
    upside = b.Line("EPILUT HN", line(*row[1]).boxes[:9], 9, True, (-1.0, 0.0))
    lines = [line(*r) for r in row] + [upside]
    new = "2 RUE DU MODELE"
    out = copie.image_page(sheet(row)[0], lines, [(0, 0, 2, new, _Name), (1, 0, 10, "", _Name)], [], [])
    assert written(out)[new]["size"] == pytest.approx(10, rel=0.12) and not out.small


def found(*rows) -> set:
    lines = [line(*r) for r in rows]
    lines.append(b.Line("EPILUT HN", line(60, 111, "RUE TULIP", "cour", 10).boxes, 9, True, (-1.0, 0.0)))
    return {f.value for f in b.detect([b.PageText(lines)]) if f.genre == "adresse"}


def test_an_address_read_in_pieces_is_proposed():
    got = found((40, 100, "MME CLAIRE VERNOLLE", "cour", 10), (40, 111, "20", "cour", 10),
                (58, 111, "RUE TULIPE", "cour", 10), (40, 122, "75012", "cour", 10), (88, 122, "PARIS", "cour", 10))
    assert {"20 RUE TULIPE", "75012 PARIS"} <= got


def test_the_cells_of_a_table_are_no_address():
    assert not found((40, 100, "75012", "helv", 10), (88, 100, "Obligations", "helv", 10),
                     (40, 111, "20", "helv", 10), (58, 111, "Parts", "helv", 10))


def test_an_address_in_capitals_stays_in_capitals():
    item = b.item_of("0", "adresse", b.key_of("adresse", "20 RUE TULIPE"), "20 RUE TULIPE", b.Book())
    some = {text: "".join(t[2] for h in b.Finder([item]).hits(text) for t in h.tokens)
            for text in ("20 RUE TULIPE", "20 rue Tulipe")}
    assert some["20 RUE TULIPE"] == some["20 rue Tulipe"].upper() != some["20 rue Tulipe"]

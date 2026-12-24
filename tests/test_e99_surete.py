"""Step 99: nothing legible is left of a value painted over on a scan, whatever the lines around it; the
initial inside a name goes with it; a shading that draws a value does not stay. All is invented, and
judged on the pixels of the copy or on its bytes."""

from __future__ import annotations

import numpy as np
import pymupdf
import pytest

from app.engine import biffage as b
from app.engine import biffage_copie as copie
from app.engine import biffage_encre as encre
from fixtures import e05_pdfs, e92_pdfs, e99_scans as scans
from test_e51_degrade_echantillonne import _stream

TESSDATA = str(e05_pdfs.tessdata_dir() or "")
needs_ocr = pytest.mark.skipif(not TESSDATA, reason="no tessdata")
quiet = lambda *_a: None  # noqa: E731


def items(*values: str) -> list[b.Item]:
    book = b.Book()
    return [b.item_of(f"r{k}", g := b.genre_of(v), b.key_of(g, v), v, book) for k, v in enumerate(values)]


def painted(sheet: scans.Sheet, *values: str) -> tuple[pymupdf.Document, list]:
    """The page of ``sheet`` scanned, read once and painted over; the boxes of what was found."""
    page = pymupdf.open(stream=sheet.scan(), filetype="pdf")[0]
    lines = copie.lines_of(copie.recognised(page, TESSDATA, copie.READ_DPI, False))
    pieces = [(*p, hit.item) for hit, some in b.page_hits(b.PageText(lines), b.Finder(items(*values), loose=True)) for p in some]
    return copie.image_page(page, lines, pieces, [], []), [copie._box_at(lines, p) for p in pieces]


def cut(sheet: scans.Sheet, out: pymupdf.Document, boxes: list, least: float) -> list:
    """The letters found by the search of which a part is still there."""
    middle = lambda r: ((r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2)  # noqa: E731
    return [(letter, round(share, 2)) for _v, letter, box, share in scans.left(sheet, out) if share > least and letter not in "()"
            and any(q.x0 - 1 <= middle(box)[0] <= q.x1 + 1 and q.y0 - 2 <= middle(box)[1] <= q.y1 + 2 for q in boxes)]


# ---- the ink ----------------------------------------------------------------------------------

@needs_ocr
@pytest.mark.parametrize("how, least", [
    (dict(font="arial", size=10, lead=1.2), 0.1), (dict(font="times", size=10, lead=1.2), 0.1),
    (dict(font="arial", size=6.5, lead=1.2), 0.1), (dict(font="courier", size=10, lead=1.0), 0.1),
    (dict(font="arial", size=10, lead=1.0), 0.25), (dict(font="arial", size=10, lead=0.9), 0.35),
    (dict(font="arial", size=9, lead=1.2, dpi=150, blur=1.0), 0.1),
    (dict(font="times", size=10, lead=1.2, blur=0.7, noise=16), 0.1),
    (dict(font="arial", size=10, lead=1.2, turn=1), 0.1), (dict(font="arial", size=10, lead=1.2, turn=-1.5), 0.1)],
    ids=["arial", "times", "small", "tight courier", "tight", "touching", "blurred", "noisy", "askew", "askew left"])
def test_no_piece_of_a_value_is_left_between_the_lines(how, least):
    """Accents of capitals, tails, brackets; ``least`` is more where the line over it lies on the accents."""
    sheet = scans.tight(**how)
    out, boxes = painted(sheet, *scans.TIGHT_GIVEN)
    assert len(boxes) >= 6
    assert cut(sheet, out, boxes, least) == []
    if how["lead"] == 1.2 and not how.get("blur"):       # and the other lines keep their letters
        assert scans.spoiled(sheet, out) < 0.02


@needs_ocr
@pytest.mark.parametrize("lead, unsure", [(1.2, False), (0.9, True)])
def test_a_page_whose_lines_touch_is_told(lead, unsure):
    out, _boxes = painted(scans.tight("arial", 10, lead), *scans.TIGHT_GIVEN)
    assert out.unsure is unsure


def test_letters_no_word_covers_are_seen():
    sheet = scans.Sheet([(50, 100, "Compte de Claire Vernolle", "arial", 10), (50, 200, "................", "arial", 10)])
    far = 255 - sheet.picture().astype(int).mean(axis=2)
    zoom = sheet.dpi / 72
    box = tuple(int(v * zoom) for v in (50, 91, 180, 103))
    assert encre.unread(far, [], zoom) and not encre.unread(far, [box], zoom)


def test_a_bracket_is_cut_from_a_number_and_a_letter_never():
    ink = np.zeros((20, 40), bool)
    ink[:, 2:5] = ink[:, 8:18] = ink[:, 20:30] = True     # « ( », two digits
    assert 5 <= encre.cut(ink, 1, "(47", 20) <= 8
    assert 5 <= encre.cut(ink, 1, "(478", 20) <= 8        # two digits that touch
    assert encre.cut(ink, 1, "n478", 20) is None
    assert encre.cut(ink[:, 7:], 1, "(478", 20) is None   # the first mark is as wide as a digit


# ---- an initial inside a name -----------------------------------------------------------------

@pytest.mark.parametrize("text, out", [
    ("M. Jean P. Martin habite", "M. {0} {1} habite"), ("Jean P Martin", "{0} {1}"), ("Jean P.M. Martin, ici", "{0} {1}, ici"),
    ("Martin P. Jean", "{1} {0}"), ("Jean-P. Martin", "{0} {1}"), ("Jean P.\nMartin", "{0}\n{1}"),
    ("Jean à Martin", "{0} à {1}"), ("Jean, option P. Martin", "{0}, option P. {1}"), ("Part P, 12 parts", "Part P, 12 parts"),
    ("Jean P. Durand", "{0} P. Durand")])
def test_an_initial_between_two_words_of_a_name_goes_with_them(text, out):
    (one,) = items("Jean Martin")
    assert copie.replaced(text, b.Finder([one])) == out.format(*one.words.values())


def test_an_initial_the_row_knows_takes_the_one_of_its_replacement():
    (one,) = items("Jean Pierre Martin")
    first, second, last = one.words.values()
    assert copie.replaced("Jean P. Martin", b.Finder([one])) == f"{first} {second[0]}. {last}"


def test_a_name_with_an_initial_is_proposed_whole():
    text = "Titulaire : M. Jean P. Martin, au 12"
    line = b.Line(text, [(10 * k, 20, 10 * k + 9, 30) for k in range(len(text))], 0, False)
    assert [f.key for f in b.detect([b.PageText([line])]) if f.genre == "nom"] == ["jean martin"]


@needs_ocr
@pytest.mark.parametrize("pictured", [False, True], ids=["text", "scan"])
def test_the_initial_is_nowhere_in_the_copy(pictured):
    sheet = scans.Sheet([(50, 100, "Titulaire : Bruno Q. Vernolle, compte ouvert", "arial", 11), (50, 130, "Annexe Q. des clients", "arial", 11)],
                        ["Bruno Q. Vernolle"])
    with sheet.text() as doc:
        data = sheet.scan() if pictured else doc.tobytes()
    made = copie.child_make(quiet, data, TESSDATA, items("Bruno Vernolle"), [], [0], copie.child_read(quiet, data, TESSDATA)["pages"])
    assert "data" in made, made
    with pymupdf.open(stream=made["data"], filetype="pdf") as copy:
        if pictured:
            assert not scans.readable(scans.left(sheet, copy), 0.1)
        text = " ".join(copy[0].get_text().split())
    assert "Annexe Q." in text and text.count("Q.") == 1 and "Vernolle" not in text


# ---- a shading --------------------------------------------------------------------------------

def shaded(kind: str, small: bool = False) -> bytes:
    """A page that says a name in its text and draws it, or keeps it, in a shading; ``small``: painted so
    small that MuPDF gives it as no picture of the page."""
    with pymupdf.open() as src:
        page = src.new_page(width=200, height=40)
        page.insert_text((6, 28), "VERNOLLE", fontsize=26)
        pix = page.get_pixmap(colorspace=pymupdf.csGRAY, dpi=72)
    rows = [bytes(pix.samples[r * 200:(r + 1) * 200]) for r in reversed(range(40))]
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    page.insert_text((72, 100), "Client Claire Vernolle, compte ouvert", fontsize=11)
    xref = doc.get_new_xref()
    if kind == "picture":
        f = _stream(doc, "<</FunctionType 0/Domain[0 1 0 1]/Range[0 1]/Size[200 40]/BitsPerSample 8>>", b"".join(rows))
        doc.update_object(xref, f"<</ShadingType 1/ColorSpace/DeviceGray/Domain[0 1 0 1]/Matrix[200 0 0 40 72 622]/Function {f} 0 R>>")
    elif kind == "mesh":                                 # each dark pixel is two triangles
        data = b""
        for y, row in enumerate(rows):
            for x, v in enumerate(row):
                if v < 128:
                    corners = [(x, y), (x + 1, y), (x, y + 1), (x + 1, y), (x, y + 1), (x + 1, y + 1)]
                    data += b"".join(b"\0" + bytes((px, py, 0)) for px, py in corners)
        head = "/BitsPerCoordinate 8/BitsPerComponent 8/BitsPerFlag 8/Decode[72 327 622 877 0 1]"
        doc.update_object(xref, f"<</ShadingType 4/ColorSpace/DeviceGray{head}>>")
        doc.update_stream(xref, data)
    else:
        f = {"plain": lambda: "<</FunctionType 2/Domain[0 1]/C0[0.9]/C1[0.5]/N 1>>",
             "table": lambda: "%d 0 R" % _stream(doc, "<</FunctionType 0/Domain[0 1]/Range[0 1]/Size[64]/BitsPerSample 8>>",
                                                 bytes(range(128, 192))),
             "bytes": lambda: "%d 0 R" % _stream(doc, "<</FunctionType 0/Domain[0 1]/Range[0 1]/Size[64]/BitsPerSample 8>>",
                                                 b"Claire Vernolle".ljust(64, b"\x90")),
             "program": lambda: "%d 0 R" % _stream(doc, "<</FunctionType 4/Domain[0 1]/Range[0 1]>>",
                                                   b"{ % Claire Vernolle\n 0.5 mul }")}[kind]()
        doc.update_object(xref, f"<</ShadingType 2/ColorSpace/DeviceGray/Coords[72 0 272 0]/Function {f}>>")
    kind, value = doc.xref_get_key(page.xref, "Resources")
    holder, key = (int(value.split()[0]), "Shading") if kind == "xref" else (page.xref, "Resources/Shading")
    doc.xref_set_key(holder, key, f"<</Sh0 {xref} 0 R>>")
    page.set_contents(_stream(doc, "<<>>", page.read_contents() + (b" q .25 0 0 .25 100 500 cm" if small else b" q")
                              + b" 72 622 200 40 re W n /Sh0 sh Q"))
    data = doc.tobytes(garbage=3, deflate=True)
    doc.close()
    return data


@needs_ocr
@pytest.mark.parametrize("kind", ["picture", "mesh"])
def test_a_shading_that_draws_a_value_goes_with_its_page_as_an_image(kind):
    data = shaded(kind)
    assert "vernolle" in b.folded(e92_pdfs.recognised(data, TESSDATA)).split("ouvert")[-1]
    made = copie.child_make(quiet, data, TESSDATA, items("Claire Vernolle"), [], [0], copie.child_read(quiet, data, TESSDATA)["pages"])
    assert "data" in made, made
    assert made["report"]["as_images"] == [0]
    assert "vernolle" not in b.folded(e92_pdfs.recognised(made["data"], TESSDATA))


@needs_ocr
@pytest.mark.parametrize("kind, image", [("picture", True), ("mesh", True), ("bytes", True), ("program", True),
                                         ("plain", False), ("table", False)])
def test_only_a_plain_gradient_stays_in_the_file(kind, image):
    """« bytes » and « program » kept the name in the copy: the last look at the strings skipped them."""
    data = shaded(kind, small=True)
    made = copie.child_make(quiet, data, TESSDATA, items("Claire Vernolle"), [], [0], copie.child_read(quiet, data, TESSDATA)["pages"])
    assert "data" in made, made
    assert made["report"]["as_images"] == ([0] if image else [])
    with pymupdf.open(stream=made["data"], filetype="pdf") as copy:
        every = range(1, copy.xref_length())
        assert any("/ShadingType" in copy.xref_object(x) for x in every) is not image
        assert not any(b"Vernolle" in (copy.xref_stream(x) or b"") for x in every if copy.xref_is_stream(x))


def test_the_last_look_reads_the_functions_too():
    with pymupdf.open(stream=shaded("program", small=True), filetype="pdf") as doc:
        doc[0].set_contents(_stream(doc, "<<>>", b""))
        assert copie._strings(doc, b.Finder(items("Claire Vernolle")))

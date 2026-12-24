"""Step 99, security pass: values still legible in the copy of a scan, judged on its pixels, or in its
bytes. Nothing legible may stay on a page the report says nothing of. All is invented."""

from __future__ import annotations

import math
import re

import numpy as np
import pymupdf
import pytest

from app.engine import biffage as b
from app.engine import biffage_copie as copie
from app.engine import biffage_encre as encre
from fixtures import e05_pdfs, e99_scans as scans
from test_e51_degrade_echantillonne import _stream

TESSDATA = str(e05_pdfs.tessdata_dir() or "")
needs_ocr = pytest.mark.skipif(not TESSDATA, reason="no tessdata")
quiet = lambda *_a: None  # noqa: E731
FONTS = "C:/Windows/Fonts/"
LINES = ("Relevé de situation du compte au 31 décembre", "Les frais de gestion sont prélevés chaque trimestre",
         "Votre conseiller reste à votre service", "Montant des versements 1 250,75 euros", "Valeur des parts 9,97 et 125,4567")


def items(*values: str) -> list[b.Item]:
    book = b.Book()
    return [b.item_of(f"r{k}", g := b.genre_of(v), b.key_of(g, v), v, book) for k, v in enumerate(values)]


class Page:
    """A sheet written piece by piece; ``values``: what must be nowhere in the picture of the copy."""

    def __init__(self, width: float = 420, height: float = 260):
        self.doc = pymupdf.open()
        self.page = self.doc.new_page(width=width, height=height)
        self.marked: list[pymupdf.Rect] = []             # the letters of the values

    def text(self, x, y, text, value="", font="arial.ttf", size=10, rotate=0, color=(0, 0, 0)) -> None:
        with pymupdf.open() as alone:
            page = alone.new_page(width=self.page.rect.width, height=self.page.rect.height)
            for some in (self.page, page):
                some.insert_text((x, y), text, fontsize=size, rotate=rotate, color=color, fontname="F" + font[:-4], fontfile=FONTS + font)
            chars = [c for block in page.get_text("rawdict")["blocks"] for line in block["lines"] for s in line["spans"] for c in s["chars"]]
        at = scans.plain("".join(c["c"] for c in chars)).find(scans.plain(value)) if value else -1
        self.marked += [pymupdf.Rect(c["bbox"]) for c in chars[at:at + len(value)] if c["c"].isalnum()] if at >= 0 else []

    def scan(self, dpi: int = 200, blur: float = 0.0) -> bytes:
        import cv2

        pix = self.page.get_pixmap(dpi=dpi, alpha=False)
        shown = np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.stride)[:, :pix.width * 3].reshape(pix.height, pix.width, 3)
        shown = np.ascontiguousarray(cv2.GaussianBlur(shown, (0, 0), blur) if blur else shown)
        pix = pymupdf.Pixmap(pymupdf.csRGB, pix.width, pix.height, shown.tobytes(), False)
        with pymupdf.open() as out:
            page = out.new_page(width=self.page.rect.width, height=self.page.rect.height)
            page.insert_image(page.rect, stream=pix.tobytes("jpeg", jpg_quality=88))
            return out.tobytes()

    def legible(self, before: bytes, after: bytes) -> int:
        """How many letters of the values the copy still shows."""
        (was, now), zoom, count = (scans.pixels(pymupdf.open(stream=d, filetype="pdf")) for d in (before, after)), 200 / 72, 0
        for r in self.marked:
            cut = (slice(max(0, int(r.y0 * zoom)), math.ceil(r.y1 * zoom)), slice(max(0, int(r.x0 * zoom)), math.ceil(r.x1 * zoom)))
            ink = np.abs(was[cut] - np.median(was[cut])) > 60
            count += bool(ink.any()) and float((np.abs(now[cut] - was[cut])[ink] < 45).mean()) > 0.5
        return count


def biffed(data: bytes, *values: str) -> dict:
    made = copie.child_make(quiet, data, TESSDATA, items(*values), [], [0], copie.child_read(quiet, data, TESSDATA)["pages"])
    assert "data" in made, made
    return made


def judged(sheet: Page, *values: str, **how) -> tuple[int, bool]:
    """(letters of the values still legible, whether the report tells of the page)."""
    data = sheet.scan(**how)
    made = biffed(data, *values)
    return sheet.legible(data, made["data"]), bool(made["report"]["doubts"] or made["report"]["unread"])


# ---- since step 99 ------------------------------------------------------------------------------

@needs_ocr
@pytest.mark.parametrize("dpi, lead", [(200, 7.65), (150, 9.0)])
def test_accounts_written_digit_by_digit_up_the_sheet_go(dpi, lead):
    """Across, the digits of four accounts side by side make words read twice: ``_twice`` wipes them
    before the reading a quarter turn away, and nothing is found."""
    sheet, accounts = Page(), ("30004", "00828", "06880", "80604")
    for k in range(3):
        sheet.text(30, 30 + 13 * k, LINES[k])
    for k, account in enumerate(accounts):
        for j, digit in enumerate(account):
            sheet.text(60 + lead * k, 250 - 11 * j, digit, digit, size=9, rotate=90)
    assert judged(sheet, *accounts, dpi=dpi) == (0, False)


@needs_ocr
@pytest.mark.parametrize("word, value, font, size, how", [
    ('"14328)', "14328", "timesi.ttf", 10, {}), ("Client:14328;", "14328", "timesi.ttf", 11, dict(dpi=150, blur=0.6)),
    ("/Vernolle:", "Vernolle", "arial.ttf", 9, dict(dpi=150, blur=0.9))], ids=["quote and bracket", "colon", "slash"])
def test_no_end_of_a_value_stays_beside_a_mark(word, value, font, size, how):
    sheet = Page()
    for k in range(6):
        sheet.text(30, 30 + 26 * k, f"Le dossier {word} reste ouvert ici", value, font=font, size=size)
    assert judged(sheet, "Claire Vernolle", "14328", **how)[0] == 0


def test_as_many_runs_as_letters_is_no_proof():
    """« "14328) »: the quote is two runs, the last digit and the bracket are one."""
    ink = np.zeros((20, 90), bool)
    for a, z in ((1, 5), (6, 10), (11, 20), (24, 36), (37, 49), (51, 64), (66, 86)):
        ink[:, a:z] = True
    at = encre.cut(ink[:, ::-1], 1, ')82341"', 20)
    assert at is None or at < 20                         # never between « 2 » and « 8) »


# ---- before it too ------------------------------------------------------------------------------

@needs_ocr
@pytest.mark.parametrize("paper", [(0.95, 0.55, 0.15), (0.6, 0.6, 0.6), (0.35, 0.65, 0.9)], ids=["orange", "grey", "blue"])
def test_a_heading_in_black_on_a_coloured_band_goes(paper):
    """Over the columns of a table: no reading gives the line, and ``unread`` does not see it."""
    sheet = Page()
    sheet.text(30, 30, LINES[0])
    for k in range(3):
        y = 60 + 60 * k
        sheet.page.draw_rect((30, y - 11, 390, y + 5), color=None, fill=paper)
        sheet.text(36, y, "Contrat de M. Paul Vernolle, compte 14328", "Paul Vernolle")
        for x, text in ((36, f"Fonds Monde {k + 1}"), (200, "FR0010315770"), (330, f"{k + 1} 250,75")):
            sheet.text(x, y + 18, text)
            sheet.text(x, y + 33, text)
    left, told = judged(sheet, "Paul Vernolle", "14328")
    assert left == 0 or told, f"{left} letters of the name, nothing in the report"


@needs_ocr
def test_a_value_up_the_margin_near_the_text_goes():
    sheet = Page()
    for k in range(16):
        sheet.text(60, 30 + 13 * k, LINES[k % 5])
    sheet.text(55, 200, "Marc Ravenel 77215", "Marc Ravenel 77215", size=9, rotate=90)
    left, told = judged(sheet, "Marc Ravenel", "77215")
    assert left == 0 or told, f"{left} letters, nothing in the report"


@needs_ocr
def test_a_value_struck_through_goes_or_is_told():
    sheet = Page()
    sheet.text(30, 30, LINES[0])
    for k, value in enumerate(("0986-11", "14328", "Claire Vernolle", "14328")):
        sheet.text(30, 60 + 26 * k, f"Compte {value} ouvert ici", value, font="times.ttf")
        sheet.page.draw_line((30, 57.3 + 26 * k), (170, 57.3 + 26 * k), width=0.9)
    left, told = judged(sheet, "Claire Vernolle", "14328", "0986-11")
    assert left == 0 or told, f"{left} letters, nothing in the report"


@needs_ocr
@pytest.mark.parametrize("line, value, font", [
    ("Client : Илья Эскизов, compte ouvert.", "Илья Эскизов", "timesi.ttf"), ("Client : Ольга Тестова, compte ouvert.", "Ольга Тестова", "georgiai.ttf"),
    ("Nom:Эскизов/Тестова;ouvert", "Эскизов/Тестова", "arial.ttf"), ("Signé par И. Эскизов pour la banque", "И. Эскизов", "arial.ttf")],
    ids=["times italic", "georgia italic", "glued", "initial"])
def test_a_foreign_name_in_italics_glued_or_with_its_initial_goes(line, value, font):
    sheet = Page()
    for k in range(3):
        sheet.text(30, 30 + 60 * k, LINES[k])
        sheet.text(30, 58 + 60 * k, line, value, font=font, size=11)
    assert judged(sheet, "Илья Эскизов", "Ольга Тестова")[0] == 0


@pytest.mark.parametrize("text", ["Martin, Jean P.", "MARTIN Jean P.", "J.-P. Martin", "J. P. Martin"])
def test_the_initials_at_an_end_of_a_name_go_with_it(text):
    held = items("Jean Martin")
    out = copie.replaced(f"Titulaire : {text} au compte", b.Finder(held))
    kept = {word[0].upper() for word in held[0].words.values()}      # the initial of the invented name may be J or P
    assert not set(re.findall(r"\b([JP])\.", out)) - kept and len(re.findall(r"\b\w\.", out)) < 2, out


@needs_ocr
@pytest.mark.parametrize("kind", ["digits", "wide", "program"])
def test_no_value_stays_in_the_function_of_a_gradient(kind):
    """An account has no letters, and a name on two bytes no four letters in a row: ``_shaded`` and
    ``_strings`` look for these only."""
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 100), "Client Claire Vernolle, compte 14328, ouvert", fontsize=11)
    held = {"digits": b"14328", "wide": "Vernolle".encode("utf-16-be"), "program": b"14328"}[kind]
    if kind == "program":
        f = _stream(doc, "<</FunctionType 4/Domain[0 1]/Range[0 1]>>", b"{ 14328 pop 0.5 mul }")
    else:
        f = _stream(doc, "<</FunctionType 0/Domain[0 1]/Range[0 1]/Size[64]/BitsPerSample 8>>", held.ljust(64, b"\x90"))
    shade = doc.get_new_xref()
    doc.update_object(shade, f"<</ShadingType 2/ColorSpace/DeviceGray/Coords[72 0 272 0]/Function {f} 0 R>>")
    where, value = doc.xref_get_key(page.xref, "Resources")
    holder, key = (int(value.split()[0]), "Shading") if where == "xref" else (page.xref, "Resources/Shading")
    doc.xref_set_key(holder, key, f"<</Sh0 {shade} 0 R>>")
    page.set_contents(_stream(doc, "<<>>", page.read_contents() + b" q .25 0 0 .25 100 500 cm 72 622 200 40 re W n /Sh0 sh Q"))
    made = biffed(doc.tobytes(garbage=3, deflate=True), "Claire Vernolle", "14328")
    with pymupdf.open(stream=made["data"], filetype="pdf") as copy:
        assert not any(held in (copy.xref_stream(x) or b"") for x in range(1, copy.xref_length()) if copy.xref_is_stream(x))


# ---- after the corrections ---------------------------------------------------------------------

@needs_ocr
@pytest.mark.parametrize("size, dpi, ink", [(8.5, 200, (0, 0, 0)), (7, 130, (1, 1, 1)), (10, 130, (0, 0, 0))])
def test_a_label_on_colours_that_touch_goes(size, dpi, ink):
    """The slices of a chart, the cells of a table: a shape of several colours has several papers."""
    sheet = Page()
    for k, line in enumerate(LINES[:3]):
        sheet.text(30, 25 + 14 * k, line)
    for k, paper in enumerate([(0.2, 0.4, 0.8), (0.9, 0.5, 0.1), (0.3, 0.7, 0.3), (0.95, 0.85, 0.3)]):
        sheet.page.draw_rect((30 + 90 * k, 80, 120 + 90 * k, 200), color=None, fill=paper)
        sheet.text(40 + 90 * k, 130 + 7 * k, "14328", "14328", size=size, color=ink)
    left, told = judged(sheet, "Paul Vernolle", "14328", dpi=dpi)
    assert left == 0 or told, f"{left} digits, nothing in the report"


@pytest.mark.parametrize("size", [7, 8, 10, 12, 16])
@pytest.mark.parametrize("blur", [0.7, 1.1])
def test_a_small_blurred_text_is_no_band(size, blur):
    """Its letters touch: a shape as wide and as high as a thin band, wiped before it was read."""
    sheet = Page()
    sheet.text(60, 60, "Marc Ravenel 77215 mmmm", size=size)
    with pymupdf.open(stream=sheet.scan(dpi=150, blur=blur), filetype="pdf") as doc:
        pix = doc[0].get_pixmap(dpi=300)
    pixels = np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.width, pix.n)[..., :3]
    far, _ruled = encre.bared(pixels, 300 / 72)
    assert np.abs(far - (255 - pixels.astype(np.int16).mean(axis=2))).max() < 2


@needs_ocr
@pytest.mark.parametrize("value, x, size, ink", [("Marc Ravenel", 57, 9, (0, 0, 0)), ("80680", 260, 18, (0.1, 0.1, 0.7))], ids=["margin", "stamp"])
def test_a_text_across_the_lines_is_read_or_told(value, x, size, ink):
    """A name that touches the lines, a stamp over them: no reading gives it, the page must be looked at."""
    sheet = Page()
    for k in range(16):
        sheet.text(60, 30 + 12 * k, LINES[k % 5], size=9)
    sheet.text(x, 160, value, value, size=size, rotate=90, color=ink)
    left, told = judged(sheet, "Marc Ravenel", "80680", dpi=150)
    assert left == 0 or told, f"{left} letters, nothing in the report"


@needs_ocr
@pytest.mark.parametrize("turn", [0, -1.2])
def test_the_lines_of_a_statement_are_not_crossed(turn):
    with pymupdf.open(stream=scans.statement("arial", 10, 3, turn=turn, blur=0.5).scan(), filetype="pdf") as doc:
        page = doc[0]
        lines = copie.lines_of(copie.recognised(page, TESSDATA, 300))
        pix = page.get_pixmap(dpi=300)
    pixels, zoom = np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.width, pix.n)[..., :3], 300 / 72
    rows = [[(m.group(), tuple(int(v * zoom) for v in box)) for m, box in zip(re.finditer(r"\S+", li.text), copie._word_boxes(li))]
            for li in lines if li.dir == (1.0, 0.0)]
    assert len(rows) > 20 and not encre.crossed(encre.bared(pixels, zoom)[0], rows, zoom)


@needs_ocr
def test_the_pages_painted_again_are_told_one_by_one(monkeypatch):
    """100 pages took four minutes there, without a step."""
    doc, steps, turns = pymupdf.open(), [], []
    for _k in range(3):
        doc.new_page(width=300, height=200).insert_text((30, 60), "Compte 14328 ouvert")
    data = doc.tobytes()

    def check(_say, _copy, chosen, *_rest):
        turns.append(len(steps))
        return {n: copie.Leak("r0", n, "recognition") for n in chosen} if len(turns) == 1 else {}

    read = copie.child_read(lambda *_a: None, data, TESSDATA)["pages"]
    monkeypatch.setattr(copie, "_check", check)
    made = copie.child_make(lambda *step: steps.append(step), data, TESSDATA, items("14328"), [], [0, 1, 2], read)
    assert "data" in made and steps[turns[0]:turns[1]] == [("relecture", k, 3) for k in range(3)]


def test_a_long_statement_folds_each_replacement_once(monkeypatch):
    """100 pages of amounts: each value added by hand took half a minute."""
    calls, real = [], b._flat_key
    monkeypatch.setattr(b, "_flat_key", lambda text: calls.append(text) or real(text))
    book = b.Book()
    for k in range(600):
        value = f"{k + 1} 250,75"
        b.item_of(f"r{k}", b.genre_of(value), b.key_of(b.genre_of(value), value), value, book)
    assert len(calls) < 600 * 8

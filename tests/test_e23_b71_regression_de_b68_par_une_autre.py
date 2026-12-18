"""Step 23, security pass of round 4: B68 by another path, one giant letter in a handwriting
font brings back the cost fields x letters of the list of signature fields.

Defect: the fix of B68 (round 4) reaches the letters a field may touch by bisection on the
axis where the fewest start "between the field's start less the largest letter and the
field's end" (``overlay._signed``). The largest letter is that of the whole page: one letter
of the page in a handwriting font drawn at 700 pt widens that window, on both axes, to every
letter starting before the field, so ``_signed`` walks again the whole handwriting text of the
page once per field. A forged PDF of one page, 160 lines of 200 letters at 2.5 pt in a font named
``SegoeScript`` on the left, 500 thin signature fields on the right that touch no letter,
is listed by ``other_widgets`` (``GET /api/overlay/fields``, under the document lock) in
about 0.2 s; one more letter ``W`` at 700 pt makes it several seconds, linear in fields times
letters, as before B68.

Expected, as for B52 and B68: the time of ``other_widgets`` does not multiply the text of the
page by the number of signature fields, one large letter or not; the PDF is listed in well
under 1.5 s.
"""

from __future__ import annotations

import random
import time

import pymupdf
import pytest

from app.engine import document, overlay

FIELDS = 500
LINES = 160
LETTERS = 200
BOUND = 1.5  # seconds; without the giant letter the same PDF is listed in about 0.2 s


class Precondition(Exception):
    """The forged PDF is not what the test needs: no defect is claimed."""


def _forged(giant: bool) -> bytes:
    doc = pymupdf.open()
    page = doc.new_page(width=600, height=842)
    font = doc.get_new_xref()
    doc.update_object(font, "<< /Type /Font /Subtype /Type1 /BaseFont /SegoeScript "
                            "/Encoding /WinAnsiEncoding >>")
    doc.xref_set_key(page.xref, "Resources", f"<< /Font << /F1 {font} 0 R >> >>")
    word = ("abcdefghij" * (LETTERS // 10))[:LETTERS]
    ops = [f"BT /F1 2.5 Tf 10 {830 - i * 5} Td ({word}) Tj ET" for i in range(LINES)]
    if giant:
        ops.append("BT /F1 700 Tf 0 100 Td (W) Tj ET")
    content = doc.get_new_xref()
    doc.update_object(content, "<<>>")
    doc.update_stream(content, "\n".join(ops).encode("ascii"))
    doc.xref_set_key(page.xref, "Contents", f"{content} 0 R")
    for k in range(FIELDS):
        w = pymupdf.Widget()
        w.field_type = pymupdf.PDF_WIDGET_TYPE_SIGNATURE
        w.field_name = f"sig{k}"
        x = 330 + (k % 400) * 0.6 + 0.13
        w.rect = pymupdf.Rect(x, 5, x + 0.3, 835)
        page.add_widget(w)
    return doc.tobytes()


def _letters(page: pymupdf.Page) -> list:
    return [(s["size"], c["bbox"]) for b in page.get_text("rawdict")["blocks"] for ln in b.get("lines", [])
            for s in ln["spans"] for c in s["chars"]]


def test_one_giant_handwriting_letter_does_not_bring_back_fields_times_letters(tmp_path):
    path = tmp_path / "signatures-lettre-geante.pdf"
    path.write_bytes(_forged(giant=True))
    document.open_path(str(path), discard=True)
    with document.locked() as doc:
        # precondition, read apart: the fields, the handwriting text and its one giant letter
        page = doc[0]
        kinds = [w.field_type for w in page.widgets()]
        fonts = {s["font"] for b in page.get_text("dict")["blocks"] for ln in b.get("lines", [])
                 for s in ln["spans"]}
        letters = _letters(page)
        giants = [box for size, box in letters if size > 100]
        if kinds.count(pymupdf.PDF_WIDGET_TYPE_SIGNATURE) != FIELDS:
            raise Precondition(f"{kinds.count(pymupdf.PDF_WIDGET_TYPE_SIGNATURE)} signature fields")
        if fonts != {"SegoeScript"} or len(letters) != LINES * LETTERS + 1 or len(giants) != 1:
            raise Precondition(f"text of the page: fonts {fonts}, {len(letters)} letters, giants {giants}")
        small_right = max(box[2] for size, box in letters if size < 100)
        if small_right >= 330:
            raise Precondition(f"the small letters reach x = {small_right}, under the fields")
        t0 = time.perf_counter()
        others = overlay.other_widgets(doc)
        elapsed = time.perf_counter() - t0
    if len(others) != FIELDS or any(o.get("signed") for o in others):
        raise Precondition(f"other_widgets lists {len(others)} widgets, "
                           f"{sum(bool(o.get('signed')) for o in others)} signed")
    assert elapsed < BOUND, (f"other_widgets took {elapsed:.2f} s for {FIELDS} signature fields over "
                             f"{LINES * LETTERS} handwriting letters and one giant letter (bound {BOUND} s)")


def test_control_without_the_giant_letter(tmp_path):
    """Control, not a defect: the same PDF without the giant letter is listed fast."""
    path = tmp_path / "signatures-sans-lettre-geante.pdf"
    path.write_bytes(_forged(giant=False))
    document.open_path(str(path), discard=True)
    with document.locked() as doc:
        t0 = time.perf_counter()
        others = overlay.other_widgets(doc)
        elapsed = time.perf_counter() - t0
    assert len(others) == FIELDS
    # Control witness: the bound itself, not a third of it, so a loaded machine does not fail it (0.52 s seen).
    assert elapsed < BOUND, f"other_widgets took {elapsed:.2f} s without the giant letter"


def _page_with(ops: list, fields: list, rotate: int = 0, images: list = ()) -> pymupdf.Document:
    """A one page PDF: handwriting text drawn by ``ops`` (font /F1, SegoeScript), small
    images at ``images``, and a signature field on each rectangle of ``fields``."""
    doc = pymupdf.open()
    page = doc.new_page(width=600, height=842)
    font = doc.get_new_xref()
    doc.update_object(font, "<< /Type /Font /Subtype /Type1 /BaseFont /SegoeScript "
                            "/Encoding /WinAnsiEncoding >>")
    doc.xref_set_key(page.xref, "Resources", f"<< /Font << /F1 {font} 0 R >> >>")
    content = doc.get_new_xref()
    doc.update_object(content, "<<>>")
    doc.update_stream(content, "\n".join(ops).encode("ascii"))
    doc.xref_set_key(page.xref, "Contents", f"{content} 0 R")
    png = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 4, 4), 0).tobytes("png")
    for r in images:
        page.insert_image(pymupdf.Rect(r), stream=png)
    for k, r in enumerate(fields):
        w = pymupdf.Widget()
        w.field_type = pymupdf.PDF_WIDGET_TYPE_SIGNATURE
        w.field_name = f"sig{k}"
        w.rect = pymupdf.Rect(r)
        page.add_widget(w)
    if rotate:
        page.set_rotation(rotate)
    return pymupdf.open("pdf", doc.tobytes())


def _timed(doc: pymupdf.Document) -> tuple:
    t0 = time.perf_counter()
    others = overlay.other_widgets(doc)
    return others, time.perf_counter() - t0


def _small_text() -> list:
    word = ("abcdefghij" * (LETTERS // 10))[:LETTERS]
    return [f"BT /F1 2.5 Tf 10 {830 - i * 5} Td ({word}) Tj ET" for i in range(LINES)]


def _thin_fields() -> list:
    return [(330 + (k % 400) * 0.6 + 0.13, 5, 330 + (k % 400) * 0.6 + 0.43, 835) for k in range(FIELDS)]


VARIANTS = {
    # a hundred giant letters stacked on the left, none reaching the fields (x >= 330)
    "hundred_giants": [f"BT /F1 300 Tf 0 {k * 8} Td (W) Tj ET" for k in range(100)],
    # letters of every size from 1 pt to 400 pt, all on the left
    "every_size": [f"BT /F1 {1 + (k * 37) % 400} Tf {(k * 13) % 40} {(k * 29) % 800} Td (l) Tj ET"
                   for k in range(400)],
}


def test_giant_and_mixed_letters_cost_no_fields_times_letters():
    """Variants of B71: a hundred giant letters touching no field, letters of every size, and
    the page of the defect turned a quarter; each is listed under the bound, nothing signed."""
    cases = {name: _page_with(_small_text() + ops, _thin_fields()) for name, ops in VARIANTS.items()}
    cases["rotated_giant"] = _page_with(_small_text() + ["BT /F1 700 Tf 0 100 Td (W) Tj ET"], _thin_fields(),
                                        rotate=90)
    slow = {}
    for name, doc in cases.items():
        others, elapsed = _timed(doc)
        if len(others) != FIELDS or any(o["signed"] for o in others):
            raise Precondition(f"{name}: {len(others)} widgets, {sum(o['signed'] for o in others)} signed")
        if elapsed >= BOUND:
            slow[name] = round(elapsed, 2)
    assert not slow, f"other_widgets over the bound of {BOUND} s: {slow}"


def _reference(page: pymupdf.Page, rect: pymupdf.Rect) -> bool:
    """The verdict of _signed by walking every image and every handwriting letter, as the code
    before B68 did: an image half inside the field, or a span whose letters touching the field
    (or all of them, when the span lies inside it) are half inside."""
    zone = tuple(rect)

    def inside(b) -> bool:
        w, h = b[2] - b[0], b[3] - b[1]
        iw, ih = min(b[2], zone[2]) - max(b[0], zone[0]), min(b[3], zone[3]) - max(b[1], zone[1])
        return w > 0 and h > 0 and iw > 0 and ih > 0 and iw * ih >= 0.5 * w * h

    def touch(b) -> bool:
        return b[0] < zone[2] and zone[0] < b[2] and b[1] < zone[3] and zone[1] < b[3]

    if rect.is_empty:
        return False
    if any(inside(i["bbox"]) for i in page.get_image_info()):
        return True
    spans = [s for b in page.get_text("rawdict")["blocks"] for ln in b.get("lines", []) for s in ln["spans"]
             if s["font"].split("+")[-1].replace(" ", "").lower().startswith(overlay._HANDWRITING_KEYS)]
    for span in spans:
        boxes = [c["bbox"] for c in span["chars"] if c["c"].strip()]
        kept = [b for b in boxes if touch(b)]
        if not kept:
            continue
        whole = (min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes),
                 max(b[3] for b in boxes))
        part = (min(b[0] for b in kept), min(b[1] for b in kept), max(b[2] for b in kept),
                max(b[3] for b in kept))
        if (whole[0] >= zone[0] and whole[1] >= zone[1] and whole[2] <= zone[2] and whole[3] <= zone[3]
                and inside(whole)) or inside(part):
            return True
    return False


@pytest.mark.parametrize("seed", range(6))
def test_the_signed_verdict_is_the_walk_of_every_letter(seed):
    """The index changes no verdict: on random text of every size, random images and random
    fields (thin, small, large, on the text or beside it), turned or not, ``signed`` is the
    verdict of the walk of every letter and image."""
    rnd = random.Random(seed)
    ops = []
    for _ in range(120):
        size = rnd.choice([2, 5, 12, 30, 90, 300, 700])
        word = "".join(rnd.choice("abcWlm ") for _ in range(rnd.randint(1, 12)))
        ops.append(f"BT /F1 {size} Tf {rnd.uniform(-50, 580):.2f} {rnd.uniform(-50, 830):.2f} Td ({word}) Tj ET")
    images = []
    for _ in range(15):
        x, y, s = rnd.uniform(0, 580), rnd.uniform(0, 820), rnd.uniform(3, 80)
        images.append((x, y, x + s, y + s))
    fields = []
    for _ in range(150):
        x, y = rnd.uniform(-20, 600), rnd.uniform(-20, 842)
        w, h = rnd.choice([0.3, 3, 20, 120, 400]), rnd.choice([0.3, 3, 20, 120, 800])
        fields.append((x, y, x + w, y + h))
    doc = _page_with(ops, fields, rotate=rnd.choice([0, 90, 180, 270]), images=images)
    page = doc[0]
    others = overlay.other_widgets(doc)
    expected = {w.xref: _reference(page, w.rect) for w in page.widgets()}
    if len(others) != len(fields) or not any(expected.values()) or all(expected.values()):
        raise Precondition(f"seed {seed}: {len(others)} widgets, {sum(expected.values())} signed by the walk")
    wrong = [(o["name"], o["signed"]) for o in others if o["signed"] != expected[o["xref"]]]
    assert not wrong, f"seed {seed}: verdicts differ from the walk of every letter: {wrong}"


def test_the_index_misses_no_touching_box():
    """Every box touching a zone is among those the index hands back (``overlay._near``), on
    boxes of every size (nested giants included), reversed, flat, infinite or not a number."""
    rnd = random.Random(71)
    inf, nan = float("inf"), float("nan")
    boxes = []
    for k in range(3000):
        size = rnd.choice([0.0, 0.5, 3, 20, 200, 2000]) * rnd.random()
        x, y = rnd.uniform(-100, 700), rnd.uniform(-100, 900)
        box = (x, y, x + size * rnd.uniform(0.2, 3), y + size * rnd.uniform(0.2, 3), k)
        if k % 7 == 0:
            box = (box[2], box[3], box[0], box[1], k)  # reversed
        boxes.append(box)
    boxes += [(-inf, 10, inf, 20, "inf"), (5, nan, 9, 30, "nan"), (0, 0, 4 ** 12, 4 ** 12, "huge")]
    boxes += [(300, 300, 300 + 4 ** k, 300 + 4 ** k, f"nested{k}") for k in range(12)]
    index = overlay._index(boxes)
    missed = []
    for _ in range(3000):
        x, y = rnd.uniform(-150, 750), rnd.uniform(-150, 950)
        zone = (x, y, x + rnd.choice([0.3, 5, 60, 500]), y + rnd.choice([0.3, 5, 60, 900]))
        near = {b[4] for b in overlay._near(index, zone)}
        missed += [(zone, b[4]) for b in boxes if overlay._touch(b, zone) and b[4] not in near]
    assert not missed, f"{len(missed)} touching boxes missed, first {missed[:5]}"

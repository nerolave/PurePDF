"""Step 23, security pass of round 5: the fix of B71 brings back the cost fields x letters of
the list of signature fields (B52, B68) as soon as the handwriting letters of a page lie in one
band (lines drawn on the same baseline, or one column).

Defect: since round 5, ``overlay._index`` puts each letter box in the grid row where it starts,
on a grid of about sqrt(letters) rows spread over the height of all the letters; a box higher
than four rows is "kept apart". When every letter lies in one band (here 160 lines of 200
letters at 2.5 pt, in a font named ``SegoeScript``, drawn on the same baseline, as a PDF that
overprints its text), the band is one letter high, so every letter is higher than four rows and
every letter is kept apart; since all of them are, ``_index`` does not index them again and
hands back the flat list. ``_near`` then returns that whole list for every field, before even
testing the field against the box of the letters, and ``_signed`` walks the 32 000 letters
once per signature field. 800 thin signature fields on the right, touching no letter, are
listed by ``other_widgets`` (``GET /api/overlay/fields``, under the document lock) in several
seconds, linear in fields times letters, against well under half a second for the same text
spread on 160 lines (control below) and for the same band before round 5 (the index of B68).

Expected, as for B52, B68 and B71: the time of ``other_widgets`` does not multiply the text of
the page by the number of signature fields, whatever the layout of the letters; the PDF is
listed in well under 2.0 s.
"""

from __future__ import annotations

import time

import pymupdf
import pytest

from app.engine import document, overlay

FIELDS = 800
LINES = 160
LETTERS = 200
BOUND = 2.0  # seconds; the same text spread on 160 lines is listed in about 0.4 s. Measured
# (B82 of step 25), one band: 0.67 s alone, 1.14 s under load (eight lists at once), 2.9 s alone
# and 7.2 s under load with the walk per field of the defect


class Precondition(Exception):
    """The forged PDF is not what the test needs: no defect is claimed."""


SIGNED_V = ("<< /Type /Sig /Filter /Adobe.PPKLite /SubFilter /adbe.pkcs7.detached "
            "/ByteRange [0 0 0 0] /Contents <00> >>")
COVERED = (10, 420, 100, 460)  # over the letters from x = 10 to 100 of the band (y = 442 from the top)


def _add_field(page, name: str, rect, signed_v: bool = False) -> None:
    w = pymupdf.Widget()
    w.field_type = pymupdf.PDF_WIDGET_TYPE_SIGNATURE
    w.field_name = name
    w.rect = pymupdf.Rect(rect)
    annot = page.add_widget(w)
    if signed_v:
        page.parent.xref_set_key(annot.xref, "V", SIGNED_V)


def _forged(one_band: bool, first=(), last=()) -> bytes:
    """The page of letters and thin fields; ``first`` and ``last`` are fields (name, rect,
    signed by /V) added before and after the thin ones, in the order the list reads them."""
    doc = pymupdf.open()
    page = doc.new_page(width=600, height=842)
    font = doc.get_new_xref()
    doc.update_object(font, "<< /Type /Font /Subtype /Type1 /BaseFont /SegoeScript "
                            "/Encoding /WinAnsiEncoding >>")
    doc.xref_set_key(page.xref, "Resources", f"<< /Font << /F1 {font} 0 R >> >>")
    word = ("abcdefghij" * (LETTERS // 10))[:LETTERS]
    ops = [f"BT /F1 2.5 Tf 10 {400 if one_band else 830 - i * 5} Td ({word}) Tj ET" for i in range(LINES)]
    content = doc.get_new_xref()
    doc.update_object(content, "<<>>")
    doc.update_stream(content, "\n".join(ops).encode("ascii"))
    doc.xref_set_key(page.xref, "Contents", f"{content} 0 R")
    for field in first:
        _add_field(page, *field)
    for k in range(FIELDS):
        x = 330 + (k % 400) * 0.6 + 0.13
        _add_field(page, f"sig{k}", (x, 5, x + 0.3, 835))
    for field in last:
        _add_field(page, *field)
    return doc.tobytes()


def _listed(path) -> tuple:
    document.open_path(str(path), discard=True)
    with document.locked() as doc:
        # precondition, read apart: the fields and the handwriting text, all left of the fields
        page = doc[0]
        kinds = [w.field_type for w in page.widgets()]
        spans = [s for b in page.get_text("rawdict")["blocks"] for ln in b.get("lines", []) for s in ln["spans"]]
        fonts = {s["font"] for s in spans}
        boxes = [c["bbox"] for s in spans for c in s["chars"]]
        if kinds.count(pymupdf.PDF_WIDGET_TYPE_SIGNATURE) != FIELDS:
            raise Precondition(f"{kinds.count(pymupdf.PDF_WIDGET_TYPE_SIGNATURE)} signature fields")
        if fonts != {"SegoeScript"} or len(boxes) != LINES * LETTERS:
            raise Precondition(f"text of the page: fonts {fonts}, {len(boxes)} letters")
        if max(b[2] for b in boxes) >= 330:
            raise Precondition(f"the letters reach x = {max(b[2] for b in boxes)}, under the fields")
        band = max(b[3] for b in boxes) - min(b[1] for b in boxes)
        t0 = time.perf_counter()
        others = overlay.other_widgets(doc)
        elapsed = time.perf_counter() - t0
    if len(others) != FIELDS or any(o.get("signed") for o in others):
        raise Precondition(f"other_widgets lists {len(others)} widgets, "
                           f"{sum(bool(o.get('signed')) for o in others)} signed")
    return elapsed, band


def test_handwriting_letters_in_one_band_cost_no_fields_times_letters(tmp_path):
    path = tmp_path / "signatures-une-bande.pdf"
    path.write_bytes(_forged(one_band=True))
    elapsed, band = _listed(path)
    if band > 10:
        raise Precondition(f"the letters span {band:.1f} pt of height, not one band")
    assert elapsed < BOUND, (f"other_widgets took {elapsed:.2f} s for {FIELDS} signature fields over "
                             f"{LINES * LETTERS} handwriting letters in one band of {band:.1f} pt (bound {BOUND} s)")


def test_control_the_same_text_spread_on_lines(tmp_path):
    """Control, not a defect: the same letters spread on 160 lines are listed fast."""
    path = tmp_path / "signatures-lignes.pdf"
    path.write_bytes(_forged(one_band=False))
    elapsed, band = _listed(path)
    assert band > 700
    # Control witness: the bound itself, not a third of it, so a loaded machine does not fail it (0.60 s seen).
    assert elapsed < BOUND, f"other_widgets took {elapsed:.2f} s on the text spread on lines"


def _verdicts(path) -> dict:
    document.open_path(str(path), discard=True)
    with document.locked() as doc:
        others = overlay.other_widgets(doc)
    if len(others) != FIELDS + 3:
        raise Precondition(f"other_widgets lists {len(others)} widgets")
    return {o["name"]: o["signed"] for o in others}


@pytest.fixture(scope="module")
def budget_pdf(tmp_path_factory):
    """One band of letters, a field over handwriting judged first (under the budget), the 800
    thin fields that spend the budget, then a field over the same handwriting and a field
    signed by /V, both judged once the budget is spent."""
    path = tmp_path_factory.mktemp("b75") / "signatures-budget.pdf"
    path.write_bytes(_forged(True, first=[("covered_first", COVERED)],
                             last=[("covered_last", COVERED), ("digital_last", (400, 5, 420, 20), True)]))
    probe = pymupdf.open(str(path))
    digital = [w.field_name for w in probe[0].widgets() if w.is_signed]
    probe.close()
    if digital != ["digital_last"]:
        raise Precondition(f"fields signed by /V: {digital}")
    return path


def test_budget_spent_in_one_band_falls_back_to_the_digital_signature(budget_pdf):
    """Over the budget of the page, a field is signed only by /V: the field signed by /V stays
    signed, the field covered by handwriting is called empty ("Signer ici" shows again)."""
    if FIELDS * LINES * LETTERS <= 2 * overlay._SIGNED_BUDGET:
        raise Precondition("the thin fields do not spend the budget of the page")
    t0 = time.perf_counter()
    verdicts = _verdicts(budget_pdf)
    elapsed = time.perf_counter() - t0
    assert verdicts["digital_last"] is True
    assert verdicts["covered_last"] is False
    assert elapsed < BOUND + 1.5, f"opening and listing took {elapsed:.2f} s"


def test_under_the_budget_the_verdict_does_not_change(budget_pdf, monkeypatch):
    """The field judged before the budget is spent keeps the verdict of handwriting (signed);
    with a budget that is never reached, the field judged last gets the same verdict, so the
    fallback above is the effect of the budget alone."""
    assert _verdicts(budget_pdf)["covered_first"] is True
    monkeypatch.setattr(overlay, "_SIGNED_BUDGET", 10 ** 12)
    verdicts = _verdicts(budget_pdf)
    assert (verdicts["covered_first"], verdicts["covered_last"], verdicts["digital_last"]) == (True, True, True)

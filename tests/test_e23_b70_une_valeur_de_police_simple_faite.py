"""Step 23, security pass of round 4: a long run of digits in a value of a simple font holds
the font lookup a time that grows as the square of its length.

Defect: the fix of B66 and B67 (round 4) reads every value of a simple font through
``fonts._pdf_number``, whose ``_NUMBER.fullmatch`` (``[-+]?(?:\\d+\\.?\\d*|\\.\\d+)``) backtracks
over every split of a run of digits that is not a whole number: a forged ``/FirstChar``
written as a PDF string of 40 000 digits and one letter makes ``_simple_widths`` (called by
``_resource_plan`` for "Corriger le texte" and "Modifier le paragraphe", under the document
lock) take several seconds, four times longer for twice the digits. Before round 4,
``float()`` and ``re.findall`` read such a value in linear time.

Expected: a malformed value is refused in linear time; ``_simple_widths`` on this font
answers (None, the font not reused) in well under a second.
"""

from __future__ import annotations

import time

import pymupdf
import pytest

from app.engine import fonts
from fixtures import e23_t3a_pdfs

DIGITS = 40_000
BOUND = 1.0  # seconds; the same font with a short malformed value answers in milliseconds


class Precondition(Exception):
    """The forged PDF is not what the test needs: no defect is claimed."""


def test_a_long_malformed_firstchar_is_refused_in_linear_time():
    doc = pymupdf.open("pdf", e23_t3a_pdfs.simple_subset_pdf())
    font = doc[0].get_fonts(full=True)[0][0]
    doc.xref_set_key(font, "FirstChar", "(" + "1" * DIGITS + "x)")
    data = doc.tobytes()
    doc = pymupdf.open("pdf", data)
    # precondition, read apart: the value is the forged string, and the page still draws its lines
    kind, value = doc.xref_get_key(font, "FirstChar")
    text = doc[0].get_text()
    if kind != "string" or len(value) != DIGITS + 1:
        raise Precondition(f"FirstChar reads {kind} of {len(value)} characters")
    if any(line not in text for line in e23_t3a_pdfs.LINES):
        raise Precondition(f"the page no longer draws its lines: {text!r}")
    t0 = time.perf_counter()
    widths = fonts._simple_widths(doc, font, range(10))
    elapsed = time.perf_counter() - t0
    if widths is not None:
        raise Precondition(f"a malformed FirstChar gives widths {widths}")
    assert elapsed < BOUND, (f"_simple_widths took {elapsed:.2f} s on a /FirstChar of {DIGITS} digits "
                             f"(bound {BOUND} s)")


def _forged(key: str, value: str) -> tuple:
    doc = pymupdf.open("pdf", e23_t3a_pdfs.simple_subset_pdf())
    font = doc[0].get_fonts(full=True)[0][0]
    if key == "Widths":  # the value replaces the first element of the array
        kind, array = doc.xref_get_key(font, "Widths")
        items = array.strip()[1:-1].split()
        if kind != "array" or not items:
            raise Precondition(f"Widths reads {kind} {array!r}")
        value = "[" + " ".join([value] + items[1:]) + "]"
    doc.xref_set_key(font, key, value)
    doc = pymupdf.open("pdf", doc.tobytes())
    return doc, font


VARIANTS = {
    "digits_then_letter": ("FirstChar", "(" + "1" * DIGITS + "x)"),
    "digits_only": ("FirstChar", "(" + "1" * DIGITS + ")"),
    "point_then_digits": ("FirstChar", "(." + "1" * DIGITS + ")"),
    "nan": ("FirstChar", "(nan)"),
    "exponent": ("FirstChar", "(1e5)"),
    "underscore": ("FirstChar", "(3_2)"),
    "lastchar_digits": ("LastChar", "(" + "9" * DIGITS + "x)"),
    "width_digits": ("Widths", "(" + "1" * DIGITS + "x)"),
    "width_point_digits": ("Widths", "(." + "1" * DIGITS + ")"),
}


@pytest.mark.parametrize("name", list(VARIANTS))
def test_every_malformed_font_number_is_refused_fast(name):
    key, value = VARIANTS[name]
    doc, font = _forged(key, value)
    t0 = time.perf_counter()
    widths = fonts._simple_widths(doc, font, range(128))
    elapsed = time.perf_counter() - t0
    assert widths is None, f"{key} = {value[:20]}... gives widths"
    assert elapsed < BOUND, f"_simple_widths took {elapsed:.2f} s on {name}"


def test_a_sound_font_keeps_its_widths():
    """Control: the untouched font of B60 is still read whole, its widths positive."""
    doc = pymupdf.open("pdf", e23_t3a_pdfs.simple_subset_pdf())
    font = doc[0].get_fonts(full=True)[0][0]
    first = int(doc.xref_get_key(font, "FirstChar")[1])
    widths = fonts._simple_widths(doc, font, [first])
    assert widths and widths[first] > 0


@pytest.mark.parametrize("array", ["[(" + "1" * DIGITS + ") [500]]", "[0 [(" + "1" * DIGITS + ")]]",
                                   "[0 (" + "9" * 400 + ") 500]"], ids=["first", "width", "range_last"])
def test_a_type0_width_array_with_a_long_number_is_refused(array):
    """The same family on a Type 0 font: a long digit run of /W (a PDF string keeps it raw)
    overflowed float() and int(inf) raised out of fonts.choose; now the font is not reused."""
    t0 = time.perf_counter()
    widths = fonts._parse_widths(array)
    elapsed = time.perf_counter() - t0
    assert widths is None
    assert elapsed < BOUND
    assert fonts._parse_widths("[0 [500 600] 2 3 250]") == {0: 0.5, 1: 0.6, 2: 0.25, 3: 0.25}

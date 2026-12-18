"""Security pass of step 74: a small PDF whose page is very large makes the search of the pictures
take about ten bytes a pixel at 300 dpi.

``_seen`` draws the whole picture at 300 dpi and ``_flat`` counts its greys by ``numpy.bincount``, which
first copies the samples as integers of 8 bytes. Measured on d5e4a56 for a file of 4.7 KB: 2.4 GB for a
square page of 3 370 points, 3.8 GB for 4 500, 5.5 GB for 5 500; at 7 900 the count alone asks for
8 GB, and only past that does MuPDF refuse to draw (« Overly large image »). The page asks it as
soon as the PDF is open.

Expected: the search of the pictures holds no more than a few times what the drawing itself takes.
"""

from __future__ import annotations

import tracemalloc

import pymupdf

from app.engine import tableaux

SIDE = 3370  # points, the height of an A0 sheet: 197 million pixels at 300 dpi for the square
LIMIT = 800  # MB, four times the drawing


def _sheet() -> bytes:
    small = pymupdf.Pixmap(pymupdf.csGRAY, pymupdf.IRect(0, 0, 200, 100), False)
    small.clear_with(255)
    for x in range(0, 200, 40):
        small.set_rect(pymupdf.IRect(x, 0, x + 2, 100), (0,))
    doc = pymupdf.open()
    page = doc.new_page(width=SIDE, height=SIDE)
    for i in range(6):
        page.insert_text((20, 14 + 8 * i), "Un plan avec son titre et sa légende.", fontsize=6)
    page.insert_image(pymupdf.Rect(0, 80, SIDE, SIDE), pixmap=small, keep_proportion=False)
    data = doc.tobytes(garbage=3, deflate=True)
    doc.close()
    return data


def test_a_picture_over_a_large_page_is_searched_in_bounded_memory():
    data = _sheet()
    tableaux._child_regions(_sheet_small(data))  # the modules loaded, outside the measure
    tracemalloc.start()
    try:
        tableaux._child_regions(data)
        peak = tracemalloc.get_traced_memory()[1] / 2 ** 20
    finally:
        tracemalloc.stop()
    assert peak < LIMIT, f"{peak:.0f} MB for a file of {len(data)} bytes (the drawing alone: about 190 MB)"


def _sheet_small(data: bytes) -> bytes:
    """The same page, its picture seen at 300 points."""
    with pymupdf.open("pdf", data) as doc:
        doc[0].set_mediabox(pymupdf.Rect(0, 0, 300, 300))
        return doc.tobytes()

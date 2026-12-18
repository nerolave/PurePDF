"""Security pass of step 74: one long line at the bottom of a page freezes the whole server.

``tableaux._PAGE_NUMBER`` costs the square of the length of the line (« 1 », dots, then a letter), and
``_counts_pages`` that of the numbers of page in the line. An expression that runs holds the
interpreter: no other route answers meanwhile, and the link is asked by the page itself as soon as a
PDF with a table is open. Measured on d5e4a56: 3.2 s for 20 000 dots, 9.1 s for 30 000 (one answer of
/api/document in the page), when the text layer of the same page takes 0.04 s.

Expected: beside the reading of the pages, the search of the link costs about the length of the line.
"""

from __future__ import annotations

import time

import pymupdf
import pytest

from app.engine import document, selection, tableaux
from fixtures import e74_pdfs as F

LIMIT = 1.5  # seconds of processor beside the reading of the pages; 0.1 s when the line costs its length


class Precondition(Exception):
    """The decor of the test is not the one it needs."""


def _open(line) -> None:
    doc = pymupdf.open()
    for n in range(2):
        page = F.new_page(doc)
        F.draw(page, [F.HEAD] + F.goods(6 * n, 6), 300)
        text = line(n)
        page.insert_text((72, 800), text, fontsize=900 / len(text), fontname="helv")
    document.close()
    document.open_bytes(F.done(doc), name="pied.pdf")


def _processor(work) -> float:
    """Of this thread alone: neither the children nor the load of the machine."""
    start = time.thread_time()
    work()
    return time.thread_time() - start


@pytest.mark.parametrize("line", [
    pytest.param(lambda n: "1" + "." * 20000 + "x", id="dots"),
    pytest.param(lambda n: f"p-{n + 1}-" * 5000, id="numbers")])
def test_a_long_line_at_the_bottom_of_a_page_does_not_hold_the_server(line):
    _open(line)
    for page in (0, 1):
        letters = sum(len(w[5]) for w in selection.layer(page)["words"])
        if letters < 20000 or len(tableaux.read_pictures(page)["tables"]) != 1:
            raise Precondition(f"page {page}: {letters} letters, the long line or the table is not there")
    rev = document.info()["revision"]
    reading = _processor(lambda: (tableaux._views(0, [1], rev), tableaux._views(1, [0], rev)))
    spent = _processor(lambda: tableaux.link(0)) - reading
    print(f"reading of the pages {reading:.2f} s, the rest of the link {spent:.2f} s")
    assert spent < LIMIT, f"beside the reading of the pages, the link held the interpreter for {spent:.1f} s"

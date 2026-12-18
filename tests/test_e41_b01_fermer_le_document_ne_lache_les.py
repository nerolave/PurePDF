"""Step 41, B01: closing the document, or opening another, drops the kept reads at that very
moment, never at the next call of the selection (recette 41, point 9).

No call of the selection follows ``close`` or ``open_bytes`` before the checks: the copies of the
reads and the sources must be closed by the closing itself.
"""

from __future__ import annotations

from app.engine import document, selection
from fixtures import e41_pdfs as F
from test_e41_lecture_gardee import SMALL, _open, _read_all, reads  # noqa: F401 (fixture)


def _kept() -> list:
    assert selection._reads, "the reads must be kept before the closing"
    return [r["doc"] for r in selection._reads.values()]


def test_closing_the_document_drops_the_reads_at_once(reads):
    _open(F.scan_pdf(3, size=SMALL))
    _read_all()
    copies = _kept()
    document.close()
    assert selection._reads == {}
    assert selection._sources == {}
    assert all(c.is_closed for c in copies)


def test_opening_another_document_drops_the_reads_at_once(reads):
    _open(F.scan_pdf(3, size=SMALL))
    _read_all()
    copies = _kept()
    document.open_bytes(F.scan_pdf(2, size=SMALL), name="other.pdf")  # no explicit close
    assert selection._reads == {}
    assert all(c.is_closed for c in copies)
    _read_all()  # the reads of the new document are kept again
    assert len(selection._reads) == 2

"""Step 25, B71 (regression of B14, 02/B13): a whole PDF followed by more than 1024 bytes of
padding was refused as cut.

Defect: ``pages._open_source`` looked for ``%%EOF`` in the last 1024 bytes of the file only,
so a whole PDF followed by blanks or NUL bytes (padding added by a transfer or a disk tool)
was refused ``pdf_truncated`` by « Insérer » and « Fusionner ».

Expected: only a file really cut is refused; a whole file followed by blanks or NUL bytes,
whatever their length, goes in as before. A cut file stays refused, padded or not.
"""

from __future__ import annotations

import pytest

from app.engine import document, pages
from app.engine.document import DocumentError
from fixtures import e02_pdfs as e02
from fixtures import e25_m3_pdfs as f

TAILS = {
    "nul_2000": b"\x00" * 2000,
    "crlf_1200": b"\r\n" * 1200,
    "mixed_5000": b" \t\r\n\f\x00" * 5000,
    "nul_1mb": b"\x00" * (1 << 20),
}


@pytest.mark.parametrize("how", ["insert", "merge"])
@pytest.mark.parametrize("tail", sorted(TAILS))
def test_a_whole_pdf_followed_by_long_padding_goes_in(tail, how):
    document.open_bytes(f.words_pdf(), name="doc.pdf")
    source = [(e02.words_pdf() + TAILS[tail], "entier.pdf")]
    if how == "insert":
        info = pages.insert(source, None, 0)
    else:
        info = pages.merge(source, None)
    assert info["added"] == 5


@pytest.mark.parametrize("tail", ["", "nul_2000", "nul_1mb"])
def test_a_cut_pdf_stays_refused_padded_or_not(tail):
    document.open_bytes(f.words_pdf(), name="doc.pdf")
    revision = document.info()["revision"]
    data = e02.words_pdf()
    source = data[: len(data) // 2] + TAILS.get(tail, b"")
    with pytest.raises(DocumentError) as err:
        pages.merge([(source, "coupe.pdf")], None)
    assert err.value.code == "pdf_truncated", err.value.code
    info = document.info()
    assert info["revision"] == revision and info["page_count"] == 3 and not info["modified"]

"""Step 51, B13: on a tagged PDF, an /ActualText of the marked content of the page (inline or
in a named /Properties) kept the redacted word in the saved file.

Defect: a page draws ``/Span <</ActualText (ZORGLUB)>> BDC BT ... (ZORGLUB) Tj ET EMC`` (or
``/Span /P1 BDC``, /P1 in /Resources /Properties pointing at ``<< /ActualText (ZORGLUB) >>``).
After a mark on the word, ``structure.apply_redactions`` and ``document.save``, ``get_text``
no longer had the word, but it stayed in the content stream or in the /Properties object.

Expected (same rule as B10, prudent): on a page where a redaction is applied, every
replacement or description text of its marked content (/ActualText, /Alt, /E, /T of the
property list of a BDC or DP, inline or named in /Properties, of the page and of the Form
XObjects it paints) goes; the marking itself (BDC, EMC, /MCID) stays, and a text out of the
zone stays.
"""

from __future__ import annotations

import zlib

import pymupdf
import pytest

from app.engine import document, structure
from fixtures import e51_pdfs

SECRET = e51_pdfs.MARKED


@pytest.fixture(autouse=True)
def closed():
    yield
    document.close()


def _everywhere(source) -> str:
    """Every object source and every decompressed stream of ``source`` (a path or bytes)."""
    out = pymupdf.open(source) if isinstance(source, str) else pymupdf.open("pdf", source)
    parts = []
    for x in range(1, out.xref_length()):
        parts.append(out.xref_object(x) or "")
        if out.xref_is_stream(x):
            parts.append(out.xref_stream(x).decode("latin-1"))
            try:
                parts.append(zlib.decompress(out.xref_stream_raw(x)).decode("latin-1"))
            except zlib.error:
                pass
    out.close()
    return "\n".join(parts)


@pytest.mark.parametrize("variant", e51_pdfs.MARKED_VARIANTS)
def test_the_decor_holds_the_word_in_its_marked_content(variant):
    data = e51_pdfs.marked_content(variant)
    everything = _everywhere(data)
    for key in ("ActualText", "Alt", "E", "T"):
        assert f"/{key} ({SECRET}" in everything, f"{variant}: /{key} missing from the decor"
    assert SECRET in pymupdf.open("pdf", data)[0].get_text()


@pytest.mark.parametrize("variant", e51_pdfs.MARKED_VARIANTS)
def test_applied_zone_leaves_no_text_of_the_marked_content(tmp_path, variant):
    data = e51_pdfs.marked_content(variant)
    rect = pymupdf.open("pdf", data)[0].search_for(SECRET)[0]
    document.open_bytes(data, name="balise.pdf", discard=True)
    structure.add_marks([{"page": 0, "rects": [[rect.x0 - 2, rect.y0 - 2, rect.x1 + 2, rect.y1 + 2]]}],
                        document.info()["revision"])
    structure.apply_redactions(None, document.info()["revision"])
    path = str(tmp_path / "out.pdf")
    document.save(path)

    saved = pymupdf.open(path)
    text = saved[0].get_text()
    saved.close()
    assert SECRET not in text
    assert e51_pdfs.KEPT in text, "a text out of the zone stays"
    everything = _everywhere(path)
    assert SECRET not in everything, f"{variant}: the erased word stays in the file"
    assert SECRET not in open(path, "rb").read().decode("latin-1")
    for mark in ("BDC", "EMC", "/MCID"):
        assert mark in everything, f"{variant}: the marking {mark} stays"

"""Step 23, security pass of closing: a paragraph whose ToUnicode table gives half a UTF-16 character
makes ``POST /api/richtext/analyze`` answer 500.

Defect: the family of B30 (06/B10), fixed for ``GET /api/structure`` only. A PDF whose font maps the
code of ``A`` to ``<D800>`` in its ToUnicode table (a lone high surrogate) is opened; a click of
the paragraph tool on its line sends ``POST /api/richtext/analyze``, whose reply
(``app/engine/richtext.py``, changed by step 23) carries the text ``'\\ud800BC DEF'``, which no JSON
reply can encode: the server answers 500 Internal Server Error in plain text and the page shows an
unexpected error. Already so on 4cc04cc (control run).

Expected: a coded reply, never a 500: the analysis with every string readable (U+FFFD for the half
character), or a coded refusal (4xx with an ``error`` code), as ``/api/textedit/locate`` refuses
the same word (``textedit_unreadable``).
"""

from __future__ import annotations

import json

import httpx
import pymupdf

from app.engine import document

CMAP = (b"/CIDInit /ProcSet findresource begin 12 dict begin begincmap /CMapName /X def "
        b"1 begincodespacerange <00> <FF> endcodespacerange "
        b"1 beginbfchar <41> <D800> endbfchar endcmap CMapName currentdict /CMap defineresource pop end end")


class Precondition(Exception):
    """The forged PDF is not what the test needs: no defect is claimed."""


def _forged() -> bytes:
    doc = pymupdf.open()
    doc.new_page().insert_text((72, 100), "ABC DEF", fontname="helv", fontsize=20)
    doc = pymupdf.open(stream=doc.tobytes())
    fonts = [x for x in range(1, doc.xref_length()) if doc.xref_get_key(x, "Type")[1] == "/Font"]
    for xref in fonts:
        sx = doc.get_new_xref()
        doc.update_object(sx, "<<>>")
        doc.update_stream(sx, CMAP)
        doc.xref_set_key(xref, "ToUnicode", f"{sx} 0 R")
    return doc.tobytes()


def test_analyze_never_answers_500_on_half_a_character_of_tounicode(make_server, tmp_path):
    path = tmp_path / "demi.pdf"
    path.write_bytes(_forged())
    # precondition, read apart: the font of the line carries the forged ToUnicode table
    with pymupdf.open(path) as doc:
        tables = [doc.xref_stream(int(doc.xref_get_key(x, "ToUnicode")[1].split()[0]))
                  for x in range(1, doc.xref_length()) if doc.xref_get_key(x, "ToUnicode")[0] == "xref"]
        words = doc[0].get_text("words")
    if not tables or b"<D800>" not in tables[0] or len(words) != 2:
        raise Precondition(f"forged PDF: {len(tables)} tables, words {words!r}")
    server = make_server()
    document.open_path(str(path), discard=True)

    r = httpx.post(f"{server.url}/api/richtext/analyze", content=json.dumps({"page": 0, "points": [[80, 95]]}),
                   headers={**server.headers(), "Content-Type": "application/json"}, timeout=60)

    assert r.status_code != 500, f"POST /api/richtext/analyze: {r.status_code} {r.text[:120]}"
    if r.status_code != 200:
        assert 400 <= r.status_code < 500 and r.json().get("error"), (r.status_code, r.text[:200])

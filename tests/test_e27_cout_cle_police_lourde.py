"""Step 27, security pass: the cost of reading a forged key of version 2 is not bounded by the
key, but by the key times the size of a Windows font file.

Defect: ``textlayer._check_passages`` calls ``overlay.unsupported_chars`` once per passage, and
``unsupported_chars`` opens the font file again (``pymupdf.Font(fontfile=...)``) at each call.
A key of 500 passages (``MAX_RUNS``) in a large font installed on every Windows 11
(``win:malgun.ttf``, 13 MB) thus loads the font file 500 times: listing the texts of the
document (``/api/textlayer/list``, called when the document opens, and every edit, move,
delete or write of « Corriger » on that page, all under the lock of the document) takes
seconds per key. Measured on this PC (loaded by the run of the suite): 12.6 s for one key in
Malgun Gothic, 0.86 s in Arial, 0.05 s in Helvetica.

Expected (recette 27, point 6, and the property of the cost of a forged key): a PDF of under a
megabyte holding two such keys (two pages showing a text of 500 passages, each of 10 letters)
is listed in a few seconds at most. The bound here (5 s) is loose for a loaded PC: a read that
opens the font once per key lists the two keys in a fraction of a second.
"""

from __future__ import annotations

import json
import time

import pymupdf


from app.engine import document, overlay, textlayer
from fixtures import e03_pdfs

FONT = "win:malgun.ttf"
PASSAGES = 500
PAGES = 2
BOUND_S = 5.0
STYLE = {"size": 14, "color": "#000000", "italic": False, "underline": False}


def _key_xref(doc: pymupdf.Document) -> int:
    (xref,), = [(x,) for x, _n, r, _b in doc[0].get_xobjects()
                if r == 0 and doc.xref_get_key(x, textlayer.KEY)[0] != "null"]
    return xref


def _forged(tmp_path, font: dict) -> bytes:
    """A saved text of three passages, its key replaced by one of 500 passages in ``font``,
    the page then copied so that two pages show it."""
    document.close()
    document.open_bytes(e03_pdfs.pages_pdf(), name="e27_cout.pdf")
    passages = [{"text": t, "font": "helv", "bold": i == 1, **STYLE} for i, t in enumerate(["aa ", "bb ", "cc"])]
    textlayer.add({"page": 0, "x": 100, "y": 150, "text": "aa bb cc", "font": "helv", "bold": False,
                   **STYLE, "runs": passages})
    target = tmp_path / "base.pdf"
    document.save(str(target))
    document.close()
    doc = pymupdf.open(stream=target.read_bytes(), filetype="pdf")
    xref = _key_xref(doc)
    k = json.loads(doc.xref_get_key(xref, textlayer.KEY)[1])
    runs = [{"text": "a" * 10, "font": font["id"], "font_name": font["name"], "size": 14.0,
             "color": "#000000", "bold": i % 2 == 0, "italic": False, "underline": False}
            for i in range(PASSAGES)]
    key = {**k, "runs": runs, "font": font["id"], "font_name": font["name"], "bold": True,
           "text": "".join(p["text"] for p in runs)}
    raw = json.dumps(key, ensure_ascii=False, separators=(",", ":"))
    if len(raw) > textlayer.MAX_KEY:
        raise RuntimeError(f"precondition: the forged key is longer than MAX_KEY ({len(raw)})")
    doc.xref_set_key(xref, textlayer.KEY, pymupdf.get_pdf_str(raw))
    for _ in range(PAGES - 1):
        doc.fullcopy_page(0)
    data = doc.tobytes()
    doc.close()
    return data


def test_two_keys_of_500_passages_in_a_large_windows_font_are_listed_in_a_few_seconds(tmp_path):
    try:
        font = overlay.font_by_id(FONT)
    except Exception as exc:
        raise RuntimeError(f"precondition: {FONT} is not installed on this PC ({exc})") from None
    data = _forged(tmp_path, font)
    if len(data) > 3_000_000:
        raise RuntimeError(f"precondition: the forged PDF weighs {len(data)} bytes")
    document.open_bytes(data, name="e27_cout.pdf")
    # the decor: two pages, each showing the forged key once (read apart from the listing)
    with document.locked() as doc:
        if doc.page_count < PAGES or any(
                doc.xref_get_key(x, textlayer.KEY)[0] != "string"
                for p in range(PAGES) for x, _n, r, _b in doc[p].get_xobjects() if r == 0):
            raise RuntimeError("precondition: the forged pages do not carry the key")
    start = time.perf_counter()
    with document.locked() as doc:
        objs = textlayer.objects(doc)
    elapsed = time.perf_counter() - start
    assert len(objs) == PAGES, objs
    assert elapsed < BOUND_S, (
        f"listing {PAGES} keys of {PASSAGES} passages in {font['name']} took {elapsed:.1f} s "
        f"(bound {BOUND_S} s): the font file is opened again for every passage")

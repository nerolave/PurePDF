"""Step 20, B11 (B12 of step 13): the watermark writes into the content of a page it does not aim at.

Defect: when two pages share their ``/Contents`` (one array object held by reference, or one
stream) and their ``/Resources``, and the content leaves a ``q`` open, ``page.wrap_contents()``
of PyMuPDF pushes its balancing streams (``q`` and ``Q``) into the shared array: the page that is
not watermarked gets instructions without visible effect.
Expected (recipe 20, point 11): the pages the watermark does not aim at keep their content streams
and their resources byte for byte (each reference followed down to its object); the page aimed at
gets the watermark and keeps its own drawing (the tests of step 13 stay green).
"""

from __future__ import annotations

import re

import pymupdf
import pytest

from app.engine import document, structure

WM = "BROUILLON"
ALL = {"print": True, "copy": True, "modify": True, "annotate": True}
# what a write may change in the dictionary of a stream without changing its bytes
_FILTER = re.compile(r"/Length\d? \d+|/Filter\s*/FlateDecode|/Filter\s*\[\s*/FlateDecode\s*\]")


def _deep(doc: pymupdf.Document, text: str, depth: int = 0) -> str:
    """``text`` with every reference replaced by its object (and the bytes of a stream)."""
    if depth > 8:
        return text

    def one(m: re.Match) -> str:
        xref = int(m.group(1))
        body = _deep(doc, _FILTER.sub("", doc.xref_object(xref, compressed=True)), depth + 1)
        if doc.xref_is_stream(xref):
            body += "stream:" + doc.xref_stream(xref).hex()
        return "{" + body + "}"

    return re.sub(r"(\d+) 0 R", one, text)


def _page_state(doc: pymupdf.Document, n: int) -> dict:
    page = doc[n]
    return {"contents": [doc.xref_stream(x) for x in page.get_contents()],
            "contents_key": _deep(doc, " ".join(doc.xref_get_key(page.xref, "Contents")[1:])),
            "resources": _deep(doc, " ".join(doc.xref_get_key(page.xref, "Resources")[1:]))}


def _shared(layout: str) -> bytes:
    """Two pages: one content (a ``q`` left open) and one resource dictionary, shared."""
    d = pymupdf.open()
    for _ in range(2):
        d.new_page(width=595, height=842)
    d[0].insert_text((72, 100), "Texte commun", fontsize=20, fontname="tiro")
    first = d[0]
    stream = b"".join(d.xref_stream(x) for x in first.get_contents())
    stream = b"q 0 0 1 rg 72 200 100 50 re f\n" + stream  # a q never closed
    content = d.get_new_xref()
    d.update_object(content, "<<>>")
    d.update_stream(content, stream)
    kind, value = d.xref_get_key(first.xref, "Resources")
    if kind == "dict":
        res = d.get_new_xref()
        d.update_object(res, value)
        value = f"{res} 0 R"
    if layout == "array":
        array = d.get_new_xref()
        d.update_object(array, f"[{content} 0 R]")
        key = f"{array} 0 R"
    else:
        key = f"{content} 0 R"
    for page in d:
        d.xref_set_key(page.xref, "Contents", key)
        d.xref_set_key(page.xref, "Resources", value)
    data = d.tobytes()
    d.close()
    return data


@pytest.mark.parametrize("layout", ["array", "stream"])
@pytest.mark.parametrize("aimed", [1, 2])
def test_watermark_leaves_the_other_page_as_it_was(tmp_path, layout, aimed):
    src = tmp_path / "src.pdf"
    src.write_bytes(_shared(layout))
    other = 2 - aimed  # 0 based index of the page not aimed at
    with pymupdf.open(src) as d:
        if d[0].get_contents() != d[1].get_contents():
            raise AssertionError("precondition: the two pages do not share their content")
        before = _page_state(d, other)
        aimed_text = d[aimed - 1].get_text()
    document.open_path(str(src), discard=True)
    target = tmp_path / "out.pdf"
    structure.write_settings(
        {"opening": {"mode": "none"}, "permissions": dict(ALL),
         "watermark": {"text": WM, "size": 48, "color": "#ff0000", "opacity": 30, "angle": 0,
                       "pages": str(aimed)}},
        str(target), False, document.info()["revision"])
    with pymupdf.open(target) as d:
        after = _page_state(d, other)
        assert WM not in d[other].get_text()
        assert WM in d[aimed - 1].get_text() and "Texte commun" in d[aimed - 1].get_text()
        assert d[aimed - 1].get_text().replace(WM, "").strip() == aimed_text.strip()
    problems = [key for key in before if before[key] != after[key]]
    assert not problems, (problems, before["contents"], after["contents"])

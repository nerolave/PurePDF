"""Step 68, security pass of turn 11: one long script shared by many direct actions is classified
again for each of them, so a 5 KB file holds the analysis for half a minute or more.

Defect: the budget of B22 (``_Budget``, app/engine/javascript.py) counts objects, not the text
read. A direct action (``<</S/JavaScript/JS 7 0 R>>``) has no number, so 64 of them in one array
all point to the same stream of 199 980 characters (just under ``MAX_CODE``) and ``_entries``
calls ``classify`` on that text 64 times (about 0.2 s each). Measured: 128 such actions, 29.5 s;
nine triggers reach ``MAX_SCRIPTS`` (500), near two minutes. The analysis runs at the opening.

Expected (prompt of the pass, recette point 1): a trapped file never freezes the analysis more
than a few seconds; it is read in bounded time, or marked « suspect » early.
"""

from __future__ import annotations

import time

import pymupdf

from app.engine import javascript as js


def _shared() -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    w = pymupdf.Widget()
    w.field_type = pymupdf.PDF_WIDGET_TYPE_TEXT
    w.field_name = "a"
    w.rect = pymupdf.Rect(50, 50, 250, 75)
    page.add_widget(w)
    widget = next(page.widgets()).xref
    unit = "var v = 1;\n"
    code = unit * ((js.MAX_CODE - 10) // len(unit))
    stream = doc.get_new_xref()
    doc.update_object(stream, "<<>>")
    doc.update_stream(stream, code.encode("latin-1"))
    many = "[" + " ".join(["<</S/JavaScript/JS %d 0 R>>" % stream] * 64) + "]"
    doc.xref_set_key(widget, "AA", "<</K %s>>" % many)
    return doc.tobytes(deflate=True)


def test_one_shared_script_read_by_64_actions_is_analysed_in_a_few_seconds():
    data = _shared()
    # precondition, read apart: a small file
    assert len(data) < 20_000, len(data)
    doc = pymupdf.open("pdf", data)
    start = time.perf_counter()
    try:
        js.analyse(doc)
    finally:
        elapsed = time.perf_counter() - start
    assert elapsed < 5, f"the analysis of a {len(data)} byte file took {elapsed:.1f} s"


def _counted(monkeypatch) -> list[int]:
    """The length of every text ``classify`` reads, its kept results cleared first."""
    calls: list[int] = []
    real = js.classify

    def counting(code):
        calls.append(len(code))
        return real(code)

    if hasattr(js, "_classed"):  # absent before the fix: no kept result to clear
        js._classed.cache_clear()
    monkeypatch.setattr(js, "classify", counting)
    return calls


def test_the_shared_script_is_classified_once_and_the_text_read_is_bounded(monkeypatch):
    calls = _counted(monkeypatch)
    scripts = js.analyse(pymupdf.open("pdf", _shared()))
    long_reads = [n for n in calls if n > 1000]
    assert len(long_reads) <= 1, f"the same long text was classified {len(long_reads)} times"
    limit = [s for s in scripts if s["key"] == "limit"]
    assert limit and limit[0]["class"] == js.SUSPECT, [s["key"] for s in scripts]
    assert "caractères" in limit[0]["reason"], limit[0]["reason"]
    assert js.dangerous(scripts)
    # what was listed before the stop stays within the budget of text
    assert sum(1 for s in scripts if s["key"] == "K") * (js.MAX_CODE - 10) <= js.MAX_TEXT


def test_a_short_script_shared_by_64_actions_is_classified_once_and_stays_a_calculation(monkeypatch):
    doc = pymupdf.open()
    page = doc.new_page()
    w = pymupdf.Widget()
    w.field_type = pymupdf.PDF_WIDGET_TYPE_TEXT
    w.field_name = "a"
    w.rect = pymupdf.Rect(50, 50, 250, 75)
    page.add_widget(w)
    widget = next(page.widgets()).xref
    stream = doc.get_new_xref()
    doc.update_object(stream, "<<>>")
    doc.update_stream(stream, b"var v = 1;")
    many = "[" + " ".join(["<</S/JavaScript/JS %d 0 R>>" % stream] * 64) + "]"
    doc.xref_set_key(widget, "AA", "<</K %s>>" % many)
    calls = _counted(monkeypatch)
    scripts = js.analyse(pymupdf.open("pdf", doc.tobytes()))
    assert [s["class"] for s in scripts] == [js.CALCULATION] * 64, js.counts(scripts)
    assert calls.count(len("var v = 1;")) == 1, calls

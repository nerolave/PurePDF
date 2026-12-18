"""Step 68, security pass of turn 11: a carriage return ends a ``//`` comment for MuPDF's engine
(mujs: CR, LF, U+2028 and U+2029 end a line), but the reader of the analysis ends it at LF only
(``_scan``, app/engine/javascript.py). The code after the CR is never read, yet it runs.

Defect: the calculation of « total » is ``// note<CR>event.value = "X"; var k = "laun" +
"chURL"; app[k]("http://example.invalid/");``. ``classify`` reads it all as one comment and says
« calculation », so the banner is green and the default « Autorisé » allows it; ``_calculate``
runs the computed call (an output, refused by the shim and said) and writes « X ».

Expected (recette points 1, 2 and 4): what runs is what was read; a script whose code reaches an
output or a name between brackets is never « calculation », or never runs under a green banner.
"""

from __future__ import annotations

import pymupdf
import pytest

from app.engine import javascript as js

URL = "http://example.invalid/"
CODE = '// note\revent.value = "X"; var k = "laun" + "chURL"; app[k]("%s");' % URL


def _lit(text: str) -> str:
    return "(" + (text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
                  .replace("\r", "\\r")) + ")"


def _form() -> tuple[pymupdf.Document, int]:
    doc = pymupdf.open()
    page = doc.new_page()
    for i, name in enumerate(("a", "total")):
        w = pymupdf.Widget()
        w.field_type = pymupdf.PDF_WIDGET_TYPE_TEXT
        w.field_name = name
        w.field_value = "1"
        w.rect = pymupdf.Rect(50, 50 + 40 * i, 250, 75 + 40 * i)
        page.add_widget(w)
    xrefs = {w.field_name: w.xref for w in page.widgets()}
    doc.xref_set_key(xrefs["total"], "AA", "<</C <</S/JavaScript/JS %s>>>>" % _lit(CODE))
    doc.xref_set_key(doc.pdf_catalog(), "AcroForm/CO", "[%d 0 R]" % xrefs["total"])
    return pymupdf.open("pdf", doc.tobytes()), xrefs["total"]


def test_code_after_a_carriage_return_in_a_comment_is_read_before_it_runs():
    doc, total = _form()
    # precondition, read apart: the run takes the text with its carriage return
    run = js._script(js._order(doc)[0], "C") or ""
    assert "\r" in run and "app[k]" in run, repr(run)
    scripts = js.analyse(doc)
    js.take_messages()
    js.activate(doc)
    try:
        js._calculate(doc)
    finally:
        js.deactivate(doc)
    refused = [m for m in js.take_messages() if m["kind"] == "refused"]
    value = js.field_value(doc, total)
    assert not (refused or value == "X") or js.dangerous(scripts), (
        f"code the analysis never read ran (refused {refused}, total {value!r}) under a green "
        f"banner: counts {js.counts(scripts)}, reason {[s['reason'] for s in scripts]}")


def test_a_line_separator_ends_a_comment_for_the_reader_too():
    """U+2028 ends a line for mujs as well: the code after it is read, never one comment."""
    code = CODE.replace("\r", "\u2028")
    assert js.classify(code)[0] != js.CALCULATION, js.classify(code)


# The whole category: every line terminator of ES5, wherever the reader reads by lines.
ENDS = {"LF": "\n", "CR": "\r", "CRLF": "\r\n", "LS": "\u2028", "PS": "\u2029"}
HIDDEN = 'var k = "laun" + "chURL"; app[k]("x");'


@pytest.mark.parametrize("end", ENDS)
def test_every_line_end_ends_a_comment(end):
    code = '// note' + ENDS[end] + HIDDEN
    assert js.classify(code)[0] == js.SUSPECT, (end, js.classify(code))


@pytest.mark.parametrize("end", ENDS)
def test_every_line_end_ends_a_regular_expression(end):
    # mujs ends the literal at the line end (a syntax error), the reader must not read past it
    code = 'var r = /a' + ENDS[end] + HIDDEN + '/;'
    assert js.classify(code)[0] == js.SUSPECT, (end, js.classify(code))


@pytest.mark.parametrize("end", ENDS)
def test_a_raw_line_end_in_a_string_is_suspect(end):
    code = 'event.value = "a' + ENDS[end] + 'b";'
    assert js.classify(code)[0] == js.SUSPECT, (end, js.classify(code))


@pytest.mark.parametrize("end", ENDS)
def test_a_continued_string_and_every_line_end_between_statements_stay_a_calculation(end):
    code = 'var a = "x\\' + ENDS[end] + 'y";' + ENDS[end] + 'event.value = a;'
    assert js.classify(code)[0] == js.CALCULATION, (end, js.classify(code))


@pytest.mark.parametrize("end", ENDS)
def test_the_head_shown_cuts_at_every_line_end(end):
    head = js._head(ENDS[end].join("l%d" % i for i in range(10)))
    assert head.split("\n") == ["l%d" % i for i in range(js.HEAD_LINES)], repr(head)


ODD = {"NUL": "\x00", "VT": "\x0b", "FF": "\x0c", "FS": "\x1c", "NEL": "\x85", "NBSP": "\xa0",
       "BOM": "\ufeff", "ZWSP": "\u200b", "EM SPACE": "\u2003", "IDEOGRAPHIC SPACE": "\u3000",
       "RLO": "\u202e"}


@pytest.mark.parametrize("name", ODD)
def test_a_character_mujs_may_read_otherwise_is_suspect_outside_a_string(name):
    code = "var a = 1;" + ODD[name] + "event.value = a;"
    assert js.classify(code)[0] == js.SUSPECT, (name, js.classify(code))


@pytest.mark.parametrize("name", ODD)
def test_the_same_character_in_a_string_stays_a_calculation(name):
    code = 'event.value = "1' + ODD[name] + '2";'
    assert js.classify(code)[0] == js.CALCULATION, (name, js.classify(code))

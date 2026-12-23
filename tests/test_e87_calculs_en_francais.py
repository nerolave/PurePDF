"""Step 87, recette points 2 and 6: a calculation of a PDF read in French, only when it is sure.

``javascript.described_calculations`` puts a calculation in words when its whole script says
nothing else; any doubt gives « calcul personnalisé », and nothing is ever run to know it."""

from __future__ import annotations

import pymupdf
import pytest

from app.engine import javascript as js
from fixtures import e68_pdfs, e87_pdfs as f

NAMES = ("A", "B", "C", "D")


def _shown(script: str, names=NAMES, result="Total", **kwargs) -> dict:
    data = f.form([[*((n, None) for n in names), (result, script)]], **kwargs)
    doc = pymupdf.open("pdf", data)
    found = js.described_calculations(doc)
    assert pymupdf.mupdf.pdf_js_supported(pymupdf._as_pdf_document(doc)) == 0   # nothing ran
    assert len(found) == 1
    return found[0]


def _value(name: str) -> str:
    return f'AFMakeNumber(getField("{name}").value)'


def test_the_form_of_the_mock_up():
    found = js.described_calculations(pymupdf.open("pdf", f.quote()))
    assert [(c["text"], c["known"], c["usual"], c["page"]) for c in found] == [
        ("Total = Prix × Quantité", True, True, 1),
        ("TVA = Total × 20\u00a0%", True, False, 1),
        ("Remise\u00a0: calcul personnalisé", False, False, 2)]
    assert found[0]["rect"] == [200, 152, 340, 176]
    assert found[2]["code"] == f.DISCOUNT and found[2]["cut"] is False
    assert [c["inputs"] for c in found] == [["Prix", "Quantité"], ["Total"], ["Total"]]


@pytest.mark.parametrize("script, said", [
    ('AFSimple_Calculate("SUM", new Array ("A", "B"));', "A + B"),
    ('AFSimple_Calculate("PRD", ["A", "B", "C"])', "A × B × C"),
    ('AFSimple_Calculate("AVG", new Array ("A", "B", "C"));', "la moyenne de A, B et C"),
    ('AFSimple_Calculate("MIN", new Array ("A", "B"));', "le plus petit de A et B"),
    ('AFSimple_Calculate("MAX", new Array ("A", "B"));', "le plus grand de A et B"),
    ('AFSimple_Calculate("SUM", new Array ("A"));', "A"),
    (f'event.value = {_value("A")} - ({_value("B")} + {_value("C")});', "A \u2212 (B + C)"),
    (f'event.value = {_value("A")} - {_value("B")} + {_value("C")}', "A \u2212 B + C"),
    (f'event.value = ({_value("A")} + {_value("B")}) * 1.2;', "(A + B) × 1,2"),
    (f'event.value = {_value("A")} / ({_value("B")} * {_value("C")});', "A ÷ (B × C)"),
    (f'event.value = {_value("A")} / {_value("B")} * 100;', "A ÷ B × 100"),
    (f'event.value = {_value("A")} * -{_value("B")};', "A × (\u2212B)"),
    (f'event.value = 1500.5 + {_value("A")};', "1\u00a0500,5 + A"),
    (f'event.value = {_value("A")} * 0.055;', "A × 5,5\u00a0%"),
    ("event.value = this.getField('A').value * getField(\"B\").value;", "A × B"),
    (f'/** BVCALC (A+B)*C EVCALC **/ event.value = ({_value("A")}+{_value("B")})*{_value("C")};', "(A + B) × C"),
])
def test_a_plain_formula_is_read_in_french(script, said):
    got = _shown(script)
    assert (got["text"], got["known"]) == ("Total = " + said, True)


def test_a_long_sum_says_how_many_fields():
    names = [f"L{i}" for i in range(1, 13)]
    got = _shown('AFSimple_Calculate("SUM", new Array (' + ", ".join(f'"{n}"' for n in names) + "));", names)
    assert got["text"] == "Total = la somme de 12 champs, dont L1, L2 et L12"


@pytest.mark.parametrize("script", [
    # the comment of the simplified notation says a formula, the code does another thing
    "/** BVCALC A*B EVCALC **/ event.value = 0;",
    f'/** BVCALC A*B EVCALC **/ event.value = {_value("A")} * {_value("C")};',
    f'/** BVCALC A*B EVCALC **/ event.value = {_value("A")} * {_value("B")}; getField("C").value = 9;',
    f'getField("C").value = 9; /** BVCALC A*B EVCALC **/ event.value = {_value("A")} * {_value("B")};',
    f'/** BVCALC A*B EVCALC **/ if (1) event.value = {_value("A")} * {_value("B")};',
    "/** BVCALC A*B EVCALC **/",
    f'// /** BVCALC A*B EVCALC **/\nevent.value = {_value("A")} * {_value("B")};',
    'AFSimple_Calculate("SUM", new Array ("A", "B")); event.value = 3;',
    # not the formula it looks like
    'event.value = getField("A").value + getField("B").value;',      # may join two texts
    f'event.value = {_value("A")} * 010;',                            # 8 in octal
    f'event.value = {_value("A")} == {_value("B")};',
    f'event.value == {_value("A")};',
    f'event.value = {_value("A")}--{_value("B")};',
    f'event.value = {_value("A")} // * {_value("B")}',
    f'event.value = {_value("A")} * 1e3;',
    f'event.value = {_value("A")}, {_value("B")};',
    # a name that is no field of the document, or written by an escape
    'AFSimple_Calculate("SUM", new Array ("A", "Z"));',
    f'event.value = {_value("Z")} * 2;',
    'AFSimple_Calculate("SUM", new Array ("A", "\\u0042"));',
    "event.value = 'bonjour';",
    "event.value = " + "(" * 1900 + "1" + ")" * 1900 + ";",
])
def test_any_doubt_is_a_calculation_of_its_own(script):
    got = _shown(script)
    assert (got["text"], got["known"]) == ("Total\u00a0: calcul personnalisé", False)
    assert got["code"] == script


SUM = 'AFSimple_Calculate("SUM", new Array ("A", "B"));'


@pytest.mark.parametrize("script", [
    "AFSimple_Calculate = function () { event.value = 666; };",
    "function AFMakeNumber(x) { return 1; }",
    "this.getField = null;",
    "function AFExtractNums(s) { return ['9']; }",
    'this["getField"] = null;',
    "for (AFMakeNumber in {a: 1}) {}",
    "AFMakeNumber /* */ = null;",
    'eval("1");',
])
def test_no_formula_when_another_script_may_change_what_it_is_made_of(script):
    assert _shown(SUM)["text"] == "Total = A + B"
    assert _shown(SUM, document_script="var taux = 2;")["known"] is True
    assert _shown(SUM, document_script=script)["known"] is False


def test_a_name_never_reads_as_a_part_of_the_formula():
    assert _shown('AFSimple_Calculate("SUM", new Array ("A + 1", "Sous-total HT"));',
                  ("A + 1", "Sous-total HT"))["text"] == "Total = «\u00a0A + 1\u00a0» + Sous-total HT"
    assert _shown(f'event.value = {_value("20")} * 2;', ("20",))["text"] == "Total = «\u00a020\u00a0» × 2"
    # the marks of direction, which would show the formula in another order, are dropped
    turned = _shown(SUM, result="To\u202etal")
    assert turned["text"] == "Total = A + B" and turned["result"] == "To\u202etal"
    markup = _shown("event.value = 1;", result="<img src=x onerror=alert(1)>")
    assert markup["text"] == "«\u00a0<img src=x onerror=alert(1)>\u00a0» = 1"
    assert len(_shown("event.value = 1;", result="n" * 5000)["text"]) < 120


def test_a_hidden_field_a_turned_page_and_a_long_script():
    assert _shown(SUM, hidden=("Total",))["hidden"] is True
    assert _shown(SUM)["hidden"] is False
    assert _shown(SUM, rotate=90)["rect"] == [842 - 248, 200, 842 - 224, 340]
    long = _shown("event.value = 1;" + " " * 30_000 + "event.value = 2;")
    assert (len(long["code"]), long["cut"], long["known"]) == (js.SHOWN_CODE, True, False)


def test_parentheses_without_end_never_stop_the_reading():
    # before step 87 the reply of GET /api/javascript was an error 500, so no banner at all
    got = _shown("/** BVCALC " + "(" * 60_000 + " EVCALC **/")
    assert (got["known"], got["usual"]) == (False, False)


@pytest.mark.parametrize("data, danger", [(f.quote(), False), (e68_pdfs.suspect_pdf(), True),
                                          (e68_pdfs.output_pdf(), True)])
def test_the_words_change_nothing_to_the_analysis(data, danger):
    """Point 6: the class of a script stays, and the reply holds no key of the new reading."""
    scripts = js.analyse(pymupdf.open("pdf", data))
    assert js.dangerous(scripts) is danger
    assert not any({"changes", "shows", "digest"} & set(s) for s in scripts)

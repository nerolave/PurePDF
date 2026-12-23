"""Step 87, defects found by the validator: a formula in words is the value MuPDF computes once the
JavaScript is allowed, or the line says « calcul personnalisé »."""

from __future__ import annotations

import json

import pymupdf
import pytest

from app.engine import javascript as js
from fixtures import e87_pdfs as f

SUM = 'AFSimple_Calculate("SUM", new Array ("A", "B"));'
VAL = {"A": "2", "B": "3", "C": "50"}


def num(name):
    return f'AFMakeNumber(getField("{name}").value)'


def look(data):
    """(the calculations said, {name: values computed once allowed})."""
    doc = pymupdf.open("pdf", data)
    said = js.described_calculations(doc)
    js.activate_calculations(doc)
    values = {}
    for page in doc:
        for w in page.widgets():
            values.setdefault(w.field_name, []).append(w.field_value)
    js.take_messages()
    return said, values


def total(said):
    return next(c for c in said if c["result"] == "Total")


def with_action(data, field, key, code):
    doc = pymupdf.open("pdf", data)
    for page in doc:
        for w in page.widgets():
            if w.field_name == field:
                doc.xref_set_key(w.xref, f"AA/{key}", f"<< /S /JavaScript /JS {f.pdf_text(code)} >>")
    return doc.tobytes()


def test_the_control():
    said, values = look(f.form([[("A", None), ("B", None), ("Total", SUM)]], values=VAL))
    assert total(said)["text"] == "Total = A + B" and values["Total"] == ["5"]


@pytest.mark.parametrize("script", [
    'getField("Total").value = 666; event.value = 1;',
    'var t = this.getField("Total"); t.value = t.value * 2; event.value = 1;',
    'getField("A").value = 100; event.value = 1;',
    'getField("Total").value += 1; event.value = 1;',
    '++getField("Total").value; event.value = 1;',
    'getField("Total")["value"] = 7; event.value = 1;',
])
def test_a_field_another_script_writes(script):
    said, _values = look(f.form([[("A", None), ("B", None), ("Total", SUM), ("Autre", script)]], values=VAL))
    assert total(said)["known"] is False


@pytest.mark.parametrize("script", [
    'getField("C").value = 9; event.value = 1;',            # writes a field the formula does not read
    'event.value = getField("A").value == 2 ? 1 : 0;',      # only reads
    'var t = getField("A").value; for (var i = 0; i < 2; i++) { t = t * 2; } event.value = t;',
])
def test_a_script_that_changes_nothing_of_it_leaves_the_formula(script):
    said, values = look(f.form([[("A", None), ("B", None), ("C", None), ("Total", SUM), ("Autre", script)]], values=VAL))
    assert (total(said)["text"], values["Total"]) == ("Total = A + B", ["5"])


@pytest.mark.parametrize("script", ['Array = function () { return ["C"]; };',
                                    'function f() { Array = function () { return ["C", "C"]; }; } f();'])
def test_array_redefined(script):
    said, _values = look(f.form([[("A", None), ("B", None), ("C", None), ("Total", SUM)]], values=VAL,
                                document_script=script))
    assert total(said)["known"] is False


def test_a_format_of_its_own_shows_another_number():
    data = f.form([[("A", None), ("B", None), ("Total", SUM)]], values=VAL)
    assert total(look(with_action(data, "Total", "F", "event.value = 666;"))[0])["known"] is False
    usual = with_action(data, "Total", "F", 'AFNumber_Format(2, 2, 0, 0, "", true);')
    assert total(look(usual)[0])["text"] == "Total = A + B"


def test_the_field_of_that_name_the_engine_reads_is_on_no_page():
    doc = pymupdf.open("pdf", f.form([[("A", None), ("B", None), ("Total", SUM)]], values=VAL))
    other = doc.get_new_xref()
    doc.update_object(other, "<< /FT /Tx /T (A) /V (1000) >>")
    fields = doc.xref_get_key(doc.pdf_catalog(), "AcroForm/Fields")[1].strip("[]")
    doc.xref_set_key(doc.pdf_catalog(), "AcroForm/Fields", f"[{other} 0 R {fields}]")
    said, values = look(doc.tobytes())
    assert values["Total"] == ["1003"] and total(said)["known"] is False


@pytest.mark.parametrize("name", ["A", "Total"])
def test_two_fields_of_one_name(name):
    doc = pymupdf.open("pdf", f.form([[("Z", None), ("A", None), ("B", None), ("Total", SUM)]], values=VAL))
    z = next(w.xref for w in doc[0].widgets() if w.field_name == "Z")
    holder = int(doc.xref_get_key(z, "Parent")[1].split()[0])   # PyMuPDF names the parent
    doc.xref_set_key(holder, "T", f"({name})")
    said, _values = look(doc.tobytes())
    assert total(said)["known"] is False
    assert total(said)["rect"][1] == 80 + 36 * 3   # the place of the field calculated, not of the other


@pytest.mark.parametrize("script", ['AFSimple_Calculate("SUM", new Array ("A", "B",));',
                                    'AFSimple_Calculate("SUM", ["A", "B",]);'])
def test_a_script_the_engine_refuses(script):
    said, values = look(f.form([[("A", None), ("B", None), ("Total", script)]], values=VAL))
    assert total(said)["known"] is False or values["Total"] == ["5"]


@pytest.mark.parametrize("real", ["Prix ", "Prix\u200b", "Prix\u3164", "Pri\u0445", "Prix\u00ad"])
def test_two_names_that_read_the_same(real):
    script = f'event.value = {num(real)} * {num("Q")};'
    said, _values = look(f.form([[("Prix", None), ("Q", None), (real, None), ("Total", script)]]))
    assert total(said)["known"] is False


@pytest.mark.parametrize("name", ["Prix x Quantité", "Prix X Quantité", "la somme de A", "A²", "A et B"])
def test_a_name_that_reads_as_a_formula_is_between_marks(name):
    said, _values = look(f.form([[(name, None), ("Total", f"event.value = {num(name)};")]]))
    assert total(said)["text"] == f"Total = «\u00a0{name}\u00a0»"


def test_a_field_listed_twenty_thousand_times_is_one_calculation():
    doc = pymupdf.open("pdf", f.form([[("A", None), ("B", None), ("Total", SUM)]], values=VAL))
    ref = doc.xref_get_key(doc.pdf_catalog(), "AcroForm/CO")[1].strip("[]").strip()
    doc.xref_set_key(doc.pdf_catalog(), "AcroForm/CO", "[" + " ".join([ref] * 20_000) + "]")
    assert len(js.described_calculations(pymupdf.open("pdf", doc.tobytes()))) == 1


def test_the_reply_is_written_in_ascii():
    """Half a pair of UTF-16 in a script or a name made GET /api/javascript fail: no banner."""
    from app.routes.javascript import _Reply
    body = _Reply({"text": "é \ud800"}).body
    assert json.loads(body) == {"text": "é \ud800"} and body.isascii()

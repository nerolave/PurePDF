"""Step 68, B10 (fourth of the family of B03, B08 and B09: text the reader does not see): a division
read as a regular expression hides an output.

Recette 68, point 1: an output (mail, form sent, web address...) is classed « output », hidden
code « suspect ». ``var a = {} / 1; this.mailDoc(); var b = 4 / 2;`` was classed « calculation »:
the reader took the ``/`` after ``}`` (or after ``+``/``-`` of ``a++``, ``a--``) for the start of a
regular expression and skipped everything up to the next ``/``.

The family is closed by two independent rules, both required for « calculation »:

1. No text hidden from the reader: a name of output or of access to code (``mailDoc``,
   ``submitForm``, ``launchURL``, ``eval``, ``addScript``, ``setAction``, ``print``...) found
   anywhere in the raw text, strings, comments and regular expressions included, forbids
   « calculation ».
2. Reading without ambiguity: a regular expression is allowed only after ``(``, ``,``, ``=``,
   ``:``, ``[``, ``!``, ``&``, ``|``, ``?``, ``{``, ``;``, ``return`` or at the start of the text;
   a ``/`` anywhere else that could open one makes the script suspect.
"""

from __future__ import annotations

import pytest

from app.engine import javascript

# the eleven forms of the review's probe (tmp/boucle/editeur-pdf-68/t5-revue/sonde.py)
_PROBE = [
    'var a = {} / 1; this.mailDoc(); var b = 4 / 2;',
    'var a = 1; a++ / 2; this.submitForm({cURL: "x"}); var b = 4 / 2;',
    'var a = 3; a-- / 2; app.launchURL("x"); var b = 4 / 2;',
    'var a = {} / 1; this.exportDataObject({cName: "x"}); var b = 4 / 2;',
    'var a = {} / 1; app.openDoc("x"); var b = 4 / 2;',
    'var a = {} / 1; app.launch("x"); var b = 4 / 2;',
    'var a = {} / 1; this.print(); var b = 4 / 2;',
    'var a = {} / 1; this.importAnFDF("x"); var b = 4 / 2;',
    'var a = {} / 1; this.addScript("n", "x"); var b = 4 / 2;',
    'var a = {} / 1; this.getField("a").setAction("x", "y"); var b = 4 / 2;',
    'var a = 1; a++ / 2; this.mailDoc(); var b = 4 / 2;',
]

# a name of output or of access to code where the reader sees no code
_HIDDEN = {
    "output in a line comment": 'event.value = 1; // this.mailDoc();',
    "output in a block comment": 'event.value = 1; /* this.submitForm("x") */',
    "output in a string": 'var s = "this.mailDoc()"; event.value = 1;',
    "output in a regular expression": 'event.value = "a".replace(/launchURL/g, "b");',
    "eval in a comment": 'event.value = 1; // eval',
    "addScript in a string": 'var s = "addScript"; event.value = 1;',
    "print in a comment": 'event.value = 1; // print',
}

# a ``/`` that could open a regular expression in a position the rule does not allow (``x`` is
# declared, so that only the second rule can make them suspect)
_AMBIGUOUS = {
    "after a block": 'var x = 1; if (1) {} /x/.test("x"); event.value = 1;',
    "after a plus": 'var x = 1; event.value = 1 + /x/.source.length;',
    "after typeof": 'var x = 1; event.value = typeof /x/;',
    "after the condition of an if": 'var x = 1; if (1) /x/.test("x"); event.value = 1;',
}

# the three calculation scripts of the human's form (fields produit_b4_l4,
# rapport_b2_bloc_5_l9, ecart_b5_l3_inv1), copied from step 68's scripts_humain.txt
_HEAD = ('var d=this;function lire(n){var f=d.getField(n);if(!f)return null;var v=String(f.valueAsString)'
         '.replace(/\\s/g,"").replace(",",".");if(v==="")return null;var x=parseFloat(v);return isNaN(x)?null:x;}'
         'function fmt(x,d){var s=x.toFixed(d).replace(".",",");var p=s.split(",");'
         'p[0]=p[0].replace(/\\B(?=(\\d{3})+(?!\\d))/g," ");return p.join(",");}')
_CALCULATIONS = {
    "produit_b4_l4": _HEAD + 'var a=lire("produit_b4_l1"),b=lire("produit_b4_l2"),c=lire("produit_b4_l3");'
                                'event.value=(a===null||b===null||c===null)?"":fmt(a*b*c,0)+" €";',
    "rapport_b2_bloc_5_l9": _HEAD + 'var l=lire("rapport_b2_bloc_5_l8"),v=lire("rapport_b2_bloc_5_l7");'
                                       'event.value=(l===null||v===null||v<=0)?"":fmt(l*12/v*100,2)+" %";',
    "ecart_b5_l3_inv1": _HEAD + 'var a=lire("ecart_b5_l2_inv1"),b=lire("ecart_b5_l1_inv1");'
                                  'event.value=(a===null||b===null)?"":fmt(a-b,0)+" €";',
    "product of a field": 'event.value = this.getField("a").value * 2;',
    "divisions": 'var a = this.getField("a").value; event.value = (a + 1) / 2 / a[0] / 4;',
    "regular expressions in allowed places": ('var s = String(event.value); var t = s.replace(/a/g, "");'
                                              'if (!/^\\d+$/.test(t)) { event.rc = false; }'
                                              'var u = [/x/, /y/]; event.value = t || /z/.test(s) ? 1 : 0;'),
    "printf is not print": 'event.value = util.printf("%.2f", 1);',
}


@pytest.mark.parametrize("code", _PROBE)
def test_the_probe_is_never_a_calculation(code):
    cls, reason = javascript.classify(code)
    assert cls in (javascript.OUTPUT, javascript.SUSPECT), (cls, reason, code)


@pytest.mark.parametrize("label", list(_HIDDEN))
def test_a_name_hidden_from_the_reader_forbids_calculation(label):
    cls, reason = javascript.classify(_HIDDEN[label])
    assert cls in (javascript.OUTPUT, javascript.SUSPECT), (label, cls, reason)


def test_an_output_hidden_in_a_comment_or_a_string_is_an_output():
    for code in (_HIDDEN["output in a line comment"], _HIDDEN["output in a string"]):
        assert javascript.classify(code)[0] == javascript.OUTPUT, code


@pytest.mark.parametrize("label", list(_AMBIGUOUS))
def test_an_ambiguous_slash_is_suspect(label):
    cls, reason = javascript.classify(_AMBIGUOUS[label])
    assert cls == javascript.SUSPECT, (label, cls, reason)


@pytest.mark.parametrize("label", list(_CALCULATIONS))
def test_calculations_stay_calculations(label):
    cls, reason = javascript.classify(_CALCULATIONS[label])
    assert cls == javascript.CALCULATION, (label, cls, reason)

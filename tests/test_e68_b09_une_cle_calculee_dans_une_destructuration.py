"""Step 68, B09 (third of the family of B03 and B08): a computed key in a destructuring is classed
« calculation ».

Recette 68, point 1, last sentence: « Un script inconnu de toutes ces règles est classé suspect. »
``let f; ({["mail"+"Doc"]: f} = this); f();`` calls ``mailDoc``: a ``[`` after ``{`` or ``,`` was
read as an array, the computed key never marked, and every name (``f``, ``this``) is known.

The rule (decision of the arbiter, closing the family): « calculation » is a white list. A script
is a calculation only if every name it uses is declared by itself or belongs to a closed vocabulary
of calculation, if every member it reaches (after ``.``, a plain string between brackets, a key of
an object or of a destructuring) belongs to that vocabulary, and if brackets hold only a number or
such a string; anything else (computed key, ``call``/``apply``, ``String.raw``, an alias of
``this`` indexed by a variable...) is suspect, unless an existing rule already reads it as output
or interaction. The three scripts of the human's form stay « calculation ».
"""

from __future__ import annotations

import pytest

from app.engine import javascript

_SUSPECT = {
    "computed key in a destructuring (review)": 'let f; ({["mail"+"Doc"]: f} = this); f();',
    "computed key after a comma": 'let a, f; ({getField: a, ["mail"+"Doc"]: f} = this); f();',
    "computed key of an object literal": 'var o = {["x"+"y"]: 1}; event.value = 1;',
    "fromCharCode": 'var n = String.fromCharCode(109); event.value = n;',
    "atob": 'var n = atob("bWFpbERvYw=="); event.value = n;',
    "String.raw": 'event.value = String.raw`a`;',
    "String.raw with raw declared": 'var raw; event.value = String.raw`a`;',
    "alias of this indexed by a variable": 'var t = this; var x = "mail" + "Doc"; t[x]();',
    "call": 'var g = this.getField; event.value = g.call(this, "a").value;',
    "call with call declared": 'var call; var g = this.getField; event.value = g.call(this, "a").value;',
    "apply": 'event.value = Math.max.apply(null, [1, 2]);',
    "shorthand key of a destructuring": 'let addScript; ({addScript} = this); addScript("a", "b");',
    "key of a destructuring out of the vocabulary": 'let g; ({getPrototypeOf: g} = Math); event.value = g;',
    "unknown global compared": 'if (globalThis == 1) { event.value = 1; }',
    "new of another constructor": 'var r = new Proxy({}, {}); event.value = 1;',
    "prototype": 'var p = Array.prototype; event.value = 1;',
    "with": 'with (this) { event.value = 1; }',
    "plain string between brackets out of the vocabulary": 'event.value = this["addScript"];',
}

_DANGEROUS = {
    "string key of a destructuring": 'let f; ({"mailDoc": f} = this); f();',
}

# the three calculation scripts of the human's form (fields produit_b4_l4,
# rapport_b2_bloc_5_l9, ecart_b5_l3_inv1), copied from step 68's scripts_humain.txt
_HEAD = ('var d=this;function lire(n){var f=d.getField(n);if(!f)return null;var v=String(f.valueAsString)'
         '.replace(/\\s/g,"").replace(",",".");if(v==="")return null;var x=parseFloat(v);return isNaN(x)?null:x;}'
         'function fmt(x,d){var s=x.toFixed(d).replace(".",",");var p=s.split(",");'
         'p[0]=p[0].replace(/\\B(?=(\\d{3})+(?!\\d))/g," ");return p.join(",");}')
_HUMAN = {
    "produit_b4_l4": _HEAD + 'var a=lire("produit_b4_l1"),b=lire("produit_b4_l2"),c=lire("produit_b4_l3");'
                                'event.value=(a===null||b===null||c===null)?"":fmt(a*b*c,0)+" €";',
    "rapport_b2_bloc_5_l9": _HEAD + 'var l=lire("rapport_b2_bloc_5_l8"),v=lire("rapport_b2_bloc_5_l7");'
                                       'event.value=(l===null||v===null||v<=0)?"":fmt(l*12/v*100,2)+" %";',
    "ecart_b5_l3_inv1": _HEAD + 'var a=lire("ecart_b5_l2_inv1"),b=lire("ecart_b5_l1_inv1");'
                                  'event.value=(a===null||b===null)?"":fmt(a-b,0)+" €";',
}

_CALCULATION = {
    "array literal after a comma": 'var p = [1, [2, 3]]; event.value = p[0] + p[1][0];',
    "array argument": 'AFSimple_Calculate("SUM", new Array ("a", "b"));',
    "new Date": 'var d = new Date(); event.value = d.getFullYear();',
    "comparison of declared names": 'var a = 1, b = 2; if (a == b) { event.value = a; } else { event.value = b; }',
}


@pytest.mark.parametrize("code", list(_SUSPECT.values()), ids=list(_SUSPECT))
def test_a_script_out_of_the_white_list_is_suspect(code):
    assert javascript.classify(code)[0] == "suspect", (code, javascript.classify(code))


@pytest.mark.parametrize("code", list(_DANGEROUS.values()), ids=list(_DANGEROUS))
def test_a_member_named_by_a_string_key_is_read(code):
    assert javascript.classify(code)[0] in ("output", "suspect"), (code, javascript.classify(code))


@pytest.mark.parametrize("code", list(_HUMAN.values()), ids=list(_HUMAN))
def test_the_scripts_of_the_human_stay_calculation(code):
    assert javascript.classify(code)[0] == "calculation", javascript.classify(code)


@pytest.mark.parametrize("code", list(_CALCULATION.values()), ids=list(_CALCULATION))
def test_plain_calculations_stay_calculation(code):
    assert javascript.classify(code)[0] == "calculation", (code, javascript.classify(code))

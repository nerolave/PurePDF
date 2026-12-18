"""Step 68, B11 (fifth of the family of B03, B08, B09 and B10: text the reader does not see): the
optional chaining escapes the rule of the brackets.

Recette 68, point 1: a script no rule knows is classed « suspect ». ``var k = "mail" + "Doc";
this?.[k]();`` was classed « calculation »: a ``[`` after ``.`` was never read as a property
between brackets, so the name computed in ``k`` passed.

The family is closed by the language MuPDF runs (mujs, MuPDF 1.28.6): ES5 only. ``?.``, ``??``,
``=>``, templates, ``...``, ``let``, ``const``, ``class``, ``async``, ``await``, ``yield``,
``import``, ``export``, ``for ... of``, computed keys and destructuring are syntax errors there.
« calculation » is read only in ES5: any token or word out of ES5 makes the script suspect.
"""

from __future__ import annotations

import pytest

from app.engine import javascript

# the three forms of the review's probe (tmp/boucle/editeur-pdf-68/t6-revue/sonde.py)
_PROBE = [
    'var k = "mail" + "Doc"; this?.[k]({bUI:false});',
    'var k = "subm" + "itForm"; this?.[k]({cURL:"http://x"});',
    'var a = this.getField("a").value; this?.["getAnnots"]();',
    'var k = "mail" + "Doc"; this?.[k]();',
    'var k = "mail" + "Doc"; this?.[k];',
]

# every token or word out of ES5, in a script that would otherwise be a calculation
_OUT_OF_ES5 = {
    "optional chaining": 'var o = this.getField("a"); event.value = o?.value;',
    "optional chaining before brackets": 'var o = [1]; event.value = o?.[0];',
    "optional call": 'var o = this.getField("a"); event.value = o.getArray?.();',
    "nullish coalescing": 'var a = this.getField("a").value; event.value = a ?? 0;',
    "nullish assignment": 'var a = this.getField("a").value; a ??= 0; event.value = a;',
    "arrow function": 'var f = (x) => x * 2; event.value = f(1);',
    "template string": 'var a = 1; event.value = `a`;',
    "spread": 'var a = [1, 2]; event.value = Math.max(...a);',
    "rest parameter": 'function f(...a) { return a.length; } event.value = f(1);',
    "let": 'let a = 1; event.value = a;',
    "const": 'const a = 1; event.value = a;',
    "class": 'class A {} event.value = 1;',
    "async": 'async function f() { return 1; } event.value = 1;',
    "await": 'var a = 1; event.value = await a;',
    "yield": 'function g() { yield 1; } event.value = 1;',
    "generator": 'function* g() { return 1; } event.value = 1;',
    "import": 'import a from "b"; event.value = 1;',
    "export": 'export var a = 1; event.value = a;',
    "for of": 'var s = 0, a = [1, 2]; for (var x of a) { s = s + x; } event.value = s;',
    "computed key": 'var k = "value"; var o = {[k]: 1}; event.value = 1;',
    "destructuring of an object": 'var {value: v} = this.getField("a"); event.value = v;',
    "destructuring of an array": 'var [a, b] = [1, 2]; event.value = a + b;',
    "destructuring assignment": 'var a = 1, b = 2; [a, b] = [b, a]; event.value = a;',
    "destructuring of an object assigned": 'var v; ({value: v} = this.getField("a")); event.value = v;',
    "destructuring parameter": 'function f({value}) { return value; } event.value = 1;',
    "default parameter": 'function f(a = 1) { return a; } event.value = f();',
    "exponent": 'var a = 2; event.value = a ** 2;',
    "binary number": 'event.value = 0b101;',
    "octal number": 'event.value = 0o17;',
}

# the three calculation scripts of the human's form, copied from step 68's scripts_humain.txt
_HEAD = ('var d=this;function lire(n){var f=d.getField(n);if(!f)return null;var v=String(f.valueAsString)'
         '.replace(/\\s/g,"").replace(",",".");if(v==="")return null;var x=parseFloat(v);return isNaN(x)?null:x;}'
         'function fmt(x,d){var s=x.toFixed(d).replace(".",",");var p=s.split(",");'
         'p[0]=p[0].replace(/\\B(?=(\\d{3})+(?!\\d))/g," ");return p.join(",");}')
_CALCULATION = {
    "produit_b4_l4": _HEAD + 'var a=lire("produit_b4_l1"),b=lire("produit_b4_l2"),c=lire("produit_b4_l3");'
                                'event.value=(a===null||b===null||c===null)?"":fmt(a*b*c,0)+" €";',
    "rapport_b2_bloc_5_l9": _HEAD + 'var l=lire("rapport_b2_bloc_5_l8"),v=lire("rapport_b2_bloc_5_l7");'
                                       'event.value=(l===null||v===null||v<=0)?"":fmt(l*12/v*100,2)+" %";',
    "ecart_b5_l3_inv1": _HEAD + 'var a=lire("ecart_b5_l2_inv1"),b=lire("ecart_b5_l1_inv1");'
                                  'event.value=(a===null||b===null)?"":fmt(a-b,0)+" €";',
    "double of a field": 'event.value = this.getField("a").value * 2;',
    "ternary before a decimal": 'var a = 1; event.value = a ? .5 : 1.5;',
    "spread in a string": 'event.value = "a ... b => c ?? d ?. e";',
    "words in a comment": 'event.value = 1; // let const class async await yield import export of',
    "of as a name": 'var of = 1; event.value = of;',
    "for in": 'var s = 0, o = {value: 1}; for (var k in o) { s = s + 1; } event.value = s;',
    "hexadecimal": 'event.value = 0x1F;',
}


@pytest.mark.parametrize("code", _PROBE)
def test_the_optional_chaining_of_the_review_is_not_a_calculation(code):
    assert javascript.classify(code)[0] in ("output", "suspect"), (code, javascript.classify(code))


@pytest.mark.parametrize("code", list(_OUT_OF_ES5.values()), ids=list(_OUT_OF_ES5))
def test_a_form_out_of_es5_is_suspect(code):
    cls, reason = javascript.classify(code)
    assert cls == "suspect", (code, cls, reason)


def test_the_reason_says_the_engine_does_not_read_it():
    cls, reason = javascript.classify('var o = this.getField("a"); event.value = o?.value;')
    assert cls == "suspect"
    assert "JavaScript que le moteur ne lit pas" in reason, reason


@pytest.mark.parametrize("code", list(_CALCULATION.values()), ids=list(_CALCULATION))
def test_es5_calculations_stay_calculation(code):
    assert javascript.classify(code)[0] == "calculation", (code, javascript.classify(code))

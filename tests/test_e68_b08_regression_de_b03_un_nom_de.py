"""Step 68, B08 (regression of B03): a name written with escapes between brackets is classed
« calculation ».

Recette 68, point 1: hidden code is suspect. ``this["\\x6dailDoc"]()`` calls ``mailDoc``, but the
string between brackets is read as written (``\\x6dailDoc``), is no plain name, and was neither
read as a name nor marked computed: the script was classed ``calculation``.

The rule (closing the family, not the case): any escape of a string or a template that names a
character by its code (``\\x..``, ``\\u....``, ``\\u{...}``, octal ``\\0`` to ``\\7``) makes the
script suspect, wherever it is; between brackets, anything else than one number or one string
without a backslash makes it suspect. The escapes of a regular expression literal do not count:
the three scripts of the human's form (step 68, ``scripts_humain.txt``) stay « calculation ».
"""

from __future__ import annotations

import pytest

from app.engine import javascript

_HIDDEN = {
    "hex escape between brackets": 'this["\\x6dailDoc"]()',
    "unicode escape between brackets": 'this["\\u006dailDoc"]({})',
    "unicode code point between brackets": 'this["\\u{6d}ailDoc"]()',
    "octal escape between brackets": 'this["\\155ailDoc"]()',
    "escape in a template between brackets": 'this[`\\x6dailDoc`]()',
    "escape in a string kept in a variable": 'var k="\\x6dailDoc";event.value=1;',
    "escape in a template alone": 'event.value=`\\u0061`;',
    "hex escape of app between brackets": 'app["\\x6caunchURL"]("http://x")',
    "string with a backslash between brackets": 'this["mail\\Doc"]()',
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


@pytest.mark.parametrize("code", list(_HIDDEN.values()), ids=list(_HIDDEN))
def test_a_character_named_by_its_code_makes_the_script_suspect(code):
    assert javascript.classify(code)[0] == "suspect", (code, javascript.classify(code))


@pytest.mark.parametrize("code", list(_HUMAN.values()), ids=list(_HUMAN))
def test_the_scripts_of_the_human_stay_calculation(code):
    assert javascript.classify(code)[0] == "calculation", javascript.classify(code)


def test_plain_escapes_and_plain_brackets_stay_calculation():
    for code in ('event.value="a\\"b\\n";', 'var p=[1,2];event.value=p[0]+p["length"];'):
        assert javascript.classify(code)[0] == "calculation", (code, javascript.classify(code))

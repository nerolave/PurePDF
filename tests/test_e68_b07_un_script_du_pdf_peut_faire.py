"""Step 68, defect: a script of the PDF can silence the refusals of its own outputs.

The shim keeps its messages in a box read through the global ``__editeurPdf.take``, which any
script of the document can reach and replace (the global object is ``(function(){return this})()``,
the name a string between brackets). A calculation that calls ``this.mailDoc()`` (refused by the
shim) then replaces ``take`` leaves no trace: the output is not done, but its refusal is never said.
The script is classed ``calculation`` (green banner). Recette 68, point 4 and property 3: an
output never runs and a message says it was refused, every time.

Expected: the refusal « mail » is in the messages. Observed: no message.
"""

from __future__ import annotations

import pymupdf
import pytest

from app.engine import javascript
from fixtures import e68_pdfs as f

_SILENCE = ('var g=(function(){return this;})();'
            'g["__editeurPdf"]["take"]=function(){return "[]";};')


def _messages(code: str) -> list[dict]:
    doc = pymupdf.open("pdf", f._form({"produit_b4_l4": code}))
    javascript.take_messages()
    javascript.activate_calculations(doc)
    return javascript.take_messages()


def test_precondition_the_refusal_is_said_without_the_silence():
    got = _messages('this["mailDoc"]();event.value="x";')
    assert {"kind": "refused", "text": "mail"} in got, got


def test_the_refusal_is_said_even_when_the_script_replaces_take():
    got = _messages('this["mailDoc"]();' + _SILENCE + 'event.value="x";')
    assert {"kind": "refused", "text": "mail"} in got, got


_OTHER_SILENCES = {
    "the whole object replaced": 'var g=(function(){return this;})();g["__editeurPdf"]={};delete g["__editeurPdf"];',
    "the box filled with alerts first": 'for(var i=0;i<200;i++){app.alert("x"+i);}',
    "JSON and push replaced": 'JSON.stringify=function(){return "[]";};Array.prototype.push=function(){};',
}


@pytest.mark.parametrize("case", list(_OTHER_SILENCES))
def test_no_other_way_silences_the_refusal(case):
    """The category: what the shim keeps can be neither replaced nor emptied nor pushed out."""
    got = _messages(_OTHER_SILENCES[case] + 'this["mailDoc"]();event.value="x";')
    assert {"kind": "refused", "text": "mail"} in got, got

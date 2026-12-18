"""Step 68, defect: a calculation stopped by MuPDF's JavaScript ends silently.

A calculation script that loops (``while(true){}``) or runs a long loop is cut short by the
JavaScript of MuPDF, which is fine, but nothing says it: no message reaches « Messages », and the
field keeps an empty or a half value. Recette 68, property of a script that loops for ever: the
document stays usable and, at worst, the calculation stops and a message says so.

Expected: after ``activate_calculations``, either the calculation went to its end (« fin »), or a
message of the scripts (``take_messages``) says it stopped. Observed: the field is empty and the
messages are ``[]``.
"""

from __future__ import annotations

import pymupdf
import pytest

from app.engine import javascript
from fixtures import e68_pdfs as f

_LOOPS = {
    "long loop": 'for(var i=0;i<3e7;i++){} event.value="fin";',
    "endless loop": 'event.value="fin"; while(true){} event.value="jamais";',
}


def _run(code: str):
    doc = pymupdf.open("pdf", f._form({"produit_b4_l4": code}))
    javascript.take_messages()
    javascript.activate_calculations(doc)
    xref = next(w.xref for w in doc[0].widgets() if w.field_name == "produit_b4_l4")
    return javascript.field_value(doc, xref), javascript.take_messages()


def test_precondition_a_short_calculation_runs_to_its_end():
    assert _run('for(var i=0;i<10;i++){} event.value="fin";') == ("fin", [])


@pytest.mark.parametrize("case", list(_LOOPS))
def test_a_calculation_cut_short_is_said(case):
    value, messages = _run(_LOOPS[case])
    if case == "long loop" and value == "fin":
        return  # went to its end: nothing to say
    assert messages, f"the calculation stopped (value {value!r}) and nothing says it"

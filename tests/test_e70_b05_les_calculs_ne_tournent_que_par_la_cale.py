"""Step 70, B05 (reported by step 69): once the write of a field raised MuPDF's flag of
recalculation, ``pdf_update_page`` (``_redraw``) ran every calculation of ``/CO`` again through
MuPDF itself, with its real ``app`` and ``document``, out of the shim. Expected: the scripts of the
fields run through the shim only, so a calculation runs once per write of a field, and the three
scripts of the human still give 9 000 €, 1 500 € and 4,80 %.

The probe is a calculation that counts its passages in the global object of the JavaScript and
writes, for each passage, ``S`` when its ``app`` is the guard of the shim (``app.response`` of the
guard is an own property of an object created from MuPDF's ``app``) and ``M`` otherwise.
"""
from __future__ import annotations

from app.engine import document
from fixtures import e68_pdfs as f
from test_e68_javascript_moteur import _call, _computed, _fields, _fill

PROBE = ('var g=(function(){return this;})();'
         'var shim=Object.getPrototypeOf(app)!==Object.prototype'
         '&&Object.prototype.hasOwnProperty.call(app,"response")'
         '&&!Object.prototype.hasOwnProperty.call(Object.getPrototypeOf(app),"response");'
         'g.passages=(g.passages||"")+(shim?"S":"M");'
         'this.getField("trace").value=g.passages;'  # a write of field.value: raises the flag
         'event.value=g.passages;')


def test_after_a_write_each_calculation_runs_once_and_through_the_shim(make_server):
    server = make_server()
    document.open_bytes(f._form({**f.OUTPUTS, "passages": PROBE}, extra_inputs=("trace",)), name="sonde.pdf")
    # the probe reads ``app`` and the global object: classed suspect, allowed with confirmation
    status, state = _call(server, "/api/javascript", {"allowed": True, "confirm": True})
    assert status == 200 and state["allowed"] is True
    before = _fields(server)[1]["passages"]["value"]
    assert before and set(before) == {"S"}, before  # the activation: through the shim only
    by = _fill(server, {"produit_b4_l1": "2"})
    after = by["passages"]["value"]
    assert after == before + "S", (before, after)  # one passage more, by the shim, none by MuPDF


def test_the_three_scripts_of_the_human_still_give_their_values(make_server):
    server = make_server()
    document.open_bytes(f.human_scripts_pdf(), name="recueil.pdf")
    _call(server, "/api/javascript", {"allowed": True})
    by = _fill(server, f.VALUES)
    assert _computed(by) == f.EXPECTED

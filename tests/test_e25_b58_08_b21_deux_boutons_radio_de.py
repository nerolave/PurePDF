"""Step 25, B58 (08/B21): two radio buttons of the same state, without RadiosInUnison,
are chosen together.

Defect: group « g » of buttons of states A, A, B, /Ff 49152 (radio, no
RadiosInUnison). Choosing the second A writes /V /A and /AS /A on both A: the
API reads both chosen (``_write_checkbox`` of ``app/engine/overlay.py`` puts the
on state on every widget whose state is the value).

Expected: one button chosen, the one clicked, read back by the API and in the
saved file (/AS). With the flag RadiosInUnison (bit 26) the buttons of one state
go together, as the PDF reference says.
"""

from __future__ import annotations

from app.engine import document
from fixtures import e25_m2_pdfs as pdfs

KIDS = [("A", "Off", ""), ("A", "Off", ""), ("B", "Off", "")]
UNISON = 49152 | (1 << 25)


def test_choosing_the_second_of_two_same_states_chooses_it_alone(tmp_path):
    document.open_bytes(pdfs.buttons("/FT/Btn/Ff 49152/T(g)/V/Off", KIDS), name="g.pdf", discard=True)
    second = pdfs.fields()[1]
    pdfs.write_field(0, second["xref"], True)
    assert [f["value"] for f in pdfs.fields()] == [False, True, False]
    out = pdfs.saved(tmp_path)
    assert pdfs.marks(out, pdfs.field_kids(out)[0]) == ["/Off", "/A", "/Off"]


def test_radios_in_unison_still_go_together():
    document.open_bytes(pdfs.buttons(f"/FT/Btn/Ff {UNISON}/T(g)/V/Off", KIDS), name="g.pdf", discard=True)
    pdfs.write_field(0, pdfs.fields()[1]["xref"], True)
    assert [f["value"] for f in pdfs.fields()] == [True, True, False]

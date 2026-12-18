"""Step 25, B59 (08/B23): a check box (kid without /T, its own /Ff 0) among the
buttons of a radio parent: ticking it leaves the chosen radio button /AS on.

Defect: parent /FT/Btn/Ff 49152/T(X)/V/A, kids without /T: rA (/AS /A, state A),
rB (/AS /Off, state B), box (/Ff 0 of its own, state Oui). set_field on box,
true, writes /V /Oui and box /AS /Oui, but rA keeps /AS /A: two marks shown.
``_group`` of ``app/engine/overlay.py`` kept only the widgets of the kind of the
one clicked, so the radio kids were left out of the write.

Expected: one widget marked, rA /AS /Off in the saved file. Rule (family of
B59 to B62): the widgets of a field are the widgets of its tree, walked from its
field dictionary, whatever kind each one says.
"""

from __future__ import annotations

from app.engine import document
from fixtures import e25_m2_pdfs as pdfs


def test_ticking_the_box_unchooses_the_radio_kid(tmp_path):
    document.open_bytes(pdfs.buttons("/FT/Btn/Ff 49152/T(X)/V/A",
                                     [("A", "A", ""), ("B", "Off", ""), ("Oui", "Off", "/Ff 0")]),
                        name="x.pdf", discard=True)
    listed = pdfs.fields()
    assert [(f["kind"], f["on_state"], f["value"]) for f in listed] == [
        ("radio", "A", True), ("radio", "B", False), ("checkbox", "Oui", False)]  # precondition
    pdfs.write_field(0, listed[2]["xref"], True)
    out = pdfs.saved(tmp_path)
    assert pdfs.marks(out, pdfs.field_kids(out)[0]) == ["/Off", "/Off", "/Oui"]
    assert [f["value"] for f in pdfs.fields()] == [False, False, True]

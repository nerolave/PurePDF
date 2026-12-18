"""Step 25, B60 (08/B24): a kid of the same radio field absent from every /Annots
keeps its former /AS on after a choice.

Defect: parent /T(R)/V/C, kids kA and kB in the /Annots of page 1, kC (/AS /C)
in no /Annots. Choosing kA writes /V /A but kC keeps /AS /C in the saved file:
``_group`` of ``app/engine/overlay.py`` only walked the widgets of the pages.

Expected: kC /AS /Off. Rule (family of B59 to B62): the widgets of a field are
the widgets of its tree, walked through /Kids from its field dictionary.
"""

from __future__ import annotations

from app.engine import document
from fixtures import e25_m2_pdfs as pdfs


def test_a_kid_out_of_the_pages_is_unchosen_too(tmp_path):
    document.open_bytes(pdfs.buttons("/FT/Btn/Ff 49152/T(R)/V/C",
                                     [("A", "Off", ""), ("B", "Off", ""), ("C", "C", "")], outside=2),
                        name="r.pdf", discard=True)
    listed = pdfs.fields()
    assert [f["on_state"] for f in listed] == ["A", "B"]  # precondition: kC on no page
    pdfs.write_field(0, listed[0]["xref"], True)
    out = pdfs.saved(tmp_path)
    assert pdfs.marks(out, pdfs.field_kids(out)[0]) == ["/A", "/Off", "/Off"]

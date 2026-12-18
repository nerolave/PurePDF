"""Step 25, B57 (08/B18): unticking by the API a widget already unticked unticks the
other, ticked, widget of the same field.

Defect: a check box field « choix » of two widgets, Oui and Non; Oui is ticked.
POST /api/overlay/field with false on Non writes /V /Off on the field: Oui reads
unticked (``_write_checkbox`` of ``app/engine/overlay.py`` writes Off for the
whole field whatever the widget said). The page only sends false on a ticked box.

Expected: no change, Non being already unticked; false on the ticked Oui still
unticks the field. A radio group keeps the rule of step 11 (a false on any of its
buttons leaves the whole group Off, ``tests/test_e11_decocher_moteur.py``).
"""

from __future__ import annotations

from app.engine import document
from fixtures import e25_m2_pdfs as pdfs


def _ticked() -> dict:
    return {f["on_state"]: f["value"] for f in pdfs.fields()}


def test_false_on_an_unticked_widget_changes_nothing(tmp_path):
    document.open_bytes(pdfs.buttons("/FT/Btn/T(choix)/V/Off", [("Oui", "Off", ""), ("Non", "Off", "")]),
                        name="choix.pdf", discard=True)
    oui, non = pdfs.fields()
    pdfs.write_field(0, oui["xref"], True)
    assert _ticked() == {"Oui": True, "Non": False}  # precondition: Oui ticked

    pdfs.write_field(0, non["xref"], False)
    assert _ticked() == {"Oui": True, "Non": False}
    out = pdfs.saved(tmp_path)
    kids = pdfs.field_kids(out)[0]
    assert pdfs.marks(out, kids) == ["/Oui", "/Off"]
    parent = int(out.xref_get_key(kids[0], "Parent")[1].split()[0])
    assert out.xref_get_key(parent, "V")[1] == "/Oui"


def test_false_on_the_ticked_widget_still_unticks_it():
    document.open_bytes(pdfs.buttons("/FT/Btn/T(choix)/V/Oui", [("Oui", "Oui", ""), ("Non", "Off", "")]),
                        name="choix.pdf", discard=True)
    oui, _non = pdfs.fields()
    pdfs.write_field(0, oui["xref"], False)
    assert _ticked() == {"Oui": False, "Non": False}

"""Step 25, check 6 of the closing passes: the early return of B57 in ``_write_checkbox`` for a
group whose widgets show different states (one ticked, one not).

Rule of step 11 (``tests/test_e11_decocher_moteur.py``): a false on any button of a radio group
leaves the whole group Off. Rule of B57 (``tests/test_e25_b57_08_b18_decocher_par_l_api.py``):
a false on a check box already unticked changes nothing of its field. What this test shows:

* a radio group of one chosen button: a false on the button not chosen still sets the whole
  group Off (the early return is for check boxes only);
* a check box field whose two widgets share one on state but show different /AS, with no /V
  (each widget then reads its own /AS): a false on the box shown unticked leaves it unticked
  and changes nothing else; a false on the box shown ticked unticks the whole field.
"""

from __future__ import annotations

from app.engine import document
from fixtures import e25_m2_pdfs as pdfs


class PreconditionError(Exception):
    """The decor of the test is not the one it needs."""


def _values() -> list[bool]:
    return [f["value"] for f in pdfs.fields()]


def test_false_on_the_radio_button_not_chosen_sets_the_group_off(tmp_path):
    document.open_bytes(pdfs.buttons("/FT/Btn/Ff 49152/T(R)/V/A", [("A", "A", ""), ("B", "Off", "")]),
                        name="radio.pdf", discard=True)
    if _values() != [True, False]:
        raise PreconditionError(f"not one button chosen: {_values()}")
    _a, b = pdfs.fields()
    pdfs.write_field(0, b["xref"], False)
    assert _values() == [False, False]
    out = pdfs.saved(tmp_path)
    kids = pdfs.field_kids(out)[0]
    assert pdfs.marks(out, kids) == ["/Off", "/Off"]
    parent = int(out.xref_get_key(kids[0], "Parent")[1].split()[0])
    assert out.xref_get_key(parent, "V")[1] == "/Off"


def test_a_box_field_of_mixed_widgets_unticks_as_its_widgets_say(tmp_path):
    document.open_bytes(pdfs.buttons("/FT/Btn/T(c)", [("Oui", "Oui", ""), ("Oui", "Off", "")]),
                        name="cases.pdf", discard=True)
    if _values() != [True, False]:
        raise PreconditionError(f"not one widget shown ticked: {_values()}")
    ticked, unticked = pdfs.fields()
    pdfs.write_field(0, unticked["xref"], False)
    assert _values() == [True, False], "a false on a box shown unticked changed its field"
    pdfs.write_field(0, ticked["xref"], False)
    assert _values() == [False, False]
    out = pdfs.saved(tmp_path)
    kids = pdfs.field_kids(out)[0]
    assert pdfs.marks(out, kids) == ["/Off", "/Off"]

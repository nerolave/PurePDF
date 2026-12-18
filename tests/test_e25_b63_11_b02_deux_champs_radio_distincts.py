"""Step 25, B63 (11/B02): two distinct radio fields of the same full name (two parents
/T(D)): a false on one writes /Off on the other.

Defect: two parents /T(D) in /AcroForm/Fields, each of two kids, each with one
button chosen (d1, d2). check_field then set_field false on the chosen kid of
the first: the second parent passes to /V /Off and its button to /AS /Off; with
true on the other kid of the first, the second parent got /V of the first.
``_group`` of ``app/engine/overlay.py`` took every widget of the full name.

Expected: the second field does not change. Rule: two field dictionaries are two
fields; widgets of one name are one field only when they are sibling widgets
without a common field dictionary (the « flat » group of step 08, B19).
"""

from __future__ import annotations

import pytest

from app.engine import document
from fixtures import e25_m2_pdfs as pdfs


@pytest.mark.parametrize("index, value", [(0, False), (1, True)], ids=["false_on_d1", "true_on_d1b"])
def test_the_other_field_of_the_same_name_is_untouched(tmp_path, index, value):
    document.open_bytes(pdfs.twin_radio_fields(), name="d.pdf", discard=True)
    listed = pdfs.fields()
    assert [(f["name"], f["on_state"], f["value"]) for f in listed] == [
        ("D", "d1", True), ("D", "d1b", False), ("D", "d2", True), ("D", "d2b", False)]  # precondition
    pdfs.write_field(0, listed[index]["xref"], value)
    assert [f["value"] for f in pdfs.fields()][2:] == [True, False]
    out = pdfs.saved(tmp_path)
    second = pdfs.field_kids(out)[1]
    parent = int(out.xref_get_key(second[0], "Parent")[1].split()[0])
    assert out.xref_get_key(parent, "V")[1] == "/d2"
    assert pdfs.marks(out, second) == ["/d2", "/Off"]

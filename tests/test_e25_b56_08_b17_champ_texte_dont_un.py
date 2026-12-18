"""Step 25, B56 (08/B17): text field of which a child widget carries its own /V:
emptying or writing answers 200 but the value read back stays the former one.

Defect: field « nom » of two widgets on two pages, /V (Ancien) on the parent and
on each child. POST /api/overlay/field "" then "Neuf": 200, but « Ancien » is read
back each time (``pdf_set_field_value`` writes /V on the head of the field, and
the /V of each widget hides it).

Expected: the value written is read back, on both widgets, before and after a
save. Rule: a text or choice value lives on the field dictionary only; the /V a
widget of the field carries is taken off at each write.
"""

from __future__ import annotations

import pytest

from app.engine import document
from fixtures import e25_m2_pdfs as pdfs


@pytest.mark.parametrize("own_values", [True, False], ids=["kids_with_v", "kids_without_v"])
def test_the_value_written_is_read_back(tmp_path, own_values):
    document.open_bytes(pdfs.text_two_pages("Ancien", own_values), name="nom.pdf", discard=True)
    listed = pdfs.fields()
    assert [(f["page"], f["value"]) for f in listed] == [(0, "Ancien"), (1, "Ancien")]  # precondition
    for value in ("", "Neuf"):
        pdfs.write_field(0, listed[0]["xref"], value)
        assert [f["value"] for f in pdfs.fields()] == [value, value]
    out = pdfs.saved(tmp_path)
    assert [w.field_value for page in out for w in page.widgets()] == ["Neuf", "Neuf"]

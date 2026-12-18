"""Step 43, point 2: the inert buttons are not settled.

« An inert button » is a check box or a radio button without any on state in its normal
appearance (step 08, B16): listed read only, any write refused. Proved on the five cases of
``tests/test_e08_b16_un_widget_de_case_sans_apparence.py``, the flag forced: once settled they
stay listed inert, the write stays refused, their image does not change; and the rule written in
``document`` (the base, which imports no module of a step) is the rule of ``overlay``.
"""

from __future__ import annotations

import importlib

import pymupdf
import pytest

from app.engine import document, overlay
from app.routes import overlay as routes
from fixtures import e43_pdfs

b16 = importlib.import_module("test_e08_b16_un_widget_de_case_sans_apparence")
CASES = list(b16.BROKEN)


def _overlay_rule(obj) -> bool:
    return overlay._button_kind(obj) in ("checkbox", "radio") and not overlay._on_states(obj)


@pytest.mark.parametrize("broken", CASES)
def test_the_rule_of_document_is_the_rule_of_overlay(broken):
    doc = pymupdf.open(stream=e43_pdfs.flagged(b16._pdf(broken)), filetype="pdf")
    try:
        seen = []
        for page in doc:
            for widget in page.widgets():
                obj = pymupdf.mupdf.pdf_annot_obj(widget._annot.this)
                seen.append((document._inert(obj), _overlay_rule(obj)))
        assert len(seen) == 3
        assert all(a == b for a, b in seen), seen
        # the case is one: one inert widget for the four broken ones, none for /AS absent
        assert sum(a for a, _b in seen) == (0 if broken == "no_as" else 1)
    finally:
        doc.close()


def _world(data: bytes, settled: bool):
    document.close()
    with e43_pdfs.world(settled):  # the whole world, the fields and the images read in it
        document.open_bytes(data, name="cases.pdf")
        listed = routes.fields()
        return listed, e43_pdfs.images()


@pytest.mark.parametrize("broken", CASES)
def test_an_inert_button_stays_inert_and_its_image_the_same(broken):
    data = e43_pdfs.flagged(b16._pdf(broken))
    before, images_before = _world(data, False)
    after, images_after = _world(data, True)
    with document.locked() as doc:
        assert e43_pdfs.flag_of(doc) is False  # settled
    assert after["fields"] == before["fields"]
    assert images_after == images_before
    if broken == "no_as":
        return
    (inert,) = [f for f in after["fields"] if f.get("no_appearance") or (f["kind"] == "checkbox"
                                                                          and f["readonly"])]
    assert inert["readonly"] is True and inert["value"] is False
    with pytest.raises(document.DocumentError) as refused:
        routes.set_field({"page": 0, "xref": inert["xref"], "value": True, "doc_token": after["doc_token"]})
    assert refused.value.code == "field_no_appearance"

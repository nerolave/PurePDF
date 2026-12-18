"""Listing the fields of « Préparer » walks the form once, not once per widget (2026-11-24).

A form of 1 776 widgets (a ReportLab form opened from a NAS) took 36 s to list by
GET /api/formprep/fields: for each top widget, ``overlay._flat_siblings`` read
/AcroForm/Fields and the /Annots of every page again. The listing holds the document
lock, so the page images waited behind it and the window froze; the page lists the
fields again after every gesture. ``overlay.SiblingIndex`` groups the candidates once.
"""
from __future__ import annotations

import pymupdf
import pytest

from app.engine import document, formprep, overlay
from fixtures.e25_m2_pdfs import _finish, _states

PAGES = 3
GROUPS = 12  # per page: a flat radio group of two widgets and a text field, all at the top


def _form() -> bytes:
    """Widgets that are each their own field, without parent, every one in
    /AcroForm/Fields and the /Annots of its page: the structure of the slow form."""
    doc = pymupdf.open()
    annots, fields = {}, []
    for p in range(PAGES):
        page = doc.new_page(width=595, height=842)
        annots[p] = []
        for g in range(GROUPS):
            y = 780 - 30 * g
            for k in range(2):
                x = doc.get_new_xref()
                doc.update_object(x, f"<</Type/Annot/Subtype/Widget/Rect[{50 + 40 * k} {y} {66 + 40 * k} {y + 16}]"
                                     f"/P {page.xref} 0 R/F 4/FT/Btn/Ff 49152/T(p{p}g{g})/AS/Off"
                                     f"{_states(doc, f'c{k}')}>>")
                annots[p].append(x)
            x = doc.get_new_xref()
            doc.update_object(x, f"<</Type/Annot/Subtype/Widget/Rect[200 {y} 400 {y + 18}]"
                                 f"/P {page.xref} 0 R/F 4/FT/Tx/T(p{p}t{g})/DA(/Helv 10 Tf 0 g)>>")
            annots[p].append(x)
        fields += annots[p]
    return _finish(doc, annots, fields)


@pytest.fixture
def walks(monkeypatch):
    """Count the full walks of the candidates of a flat group."""
    count = [0]
    real = overlay._sibling_candidates

    def counted(*args, **kwargs):
        count[0] += 1
        return real(*args, **kwargs)

    monkeypatch.setattr(overlay, "_sibling_candidates", counted)
    return count


def _listed() -> list[dict]:
    document.open_bytes(_form(), name="form.pdf")
    with document.locked() as doc:
        return formprep.list_fields(doc)["fields"]


def test_list_fields_walks_the_form_once(walks):
    fields = _listed()
    assert len(fields) == PAGES * GROUPS * 3
    # one walk for the top of the form, whatever the number of widgets
    assert walks[0] == 1


def test_flat_radio_groups_are_still_found():
    fields = _listed()
    radios = [f for f in fields if f["kind"] == "radio"]
    assert len(radios) == PAGES * GROUPS * 2
    # each widget of a flat group of two counts its sibling (B59 to B64 of step 25)
    assert all(f["widgets"] == 2 for f in radios)
    texts = [f for f in fields if f["kind"] == "text"]
    assert all(f["widgets"] == 1 for f in texts)


def test_describe_walks_the_form_once_per_call(walks):
    _listed()
    walks[0] = 0
    with document.locked() as doc:
        first = doc[0]
        xrefs = [w.xref for w in first.widgets()]
        entry = formprep.describe(doc, 0, xrefs[0])
    assert entry is not None and entry["widgets"] == 2
    assert walks[0] == 1

"""Step 30, B08: « Tout créer » (POST /api/formprep/create-many) makes no field over a field present.

Recette 30, point 2: no proposal covers a field present. An item that lies on a field of the
page, one drawn by hand since the detection included, or on an item before it, is left out and
the others are made in one step; when every item is covered nothing is written and the route
answers 409 formprep_covered. A precondition raises RuntimeError, never AssertionError.
"""

from __future__ import annotations

import pytest

from fixtures import e29_pdfs as f29
from fixtures import e30_pdfs as f30
from test_e29_formprep import Api, _open
from test_e30_formprep import _state


@pytest.fixture
def api(make_server):
    return Api(make_server())


def _rects(api) -> dict:
    return {x["name"]: x["rect"] for x in api.fields()["fields"]}


def test_an_item_on_a_field_drawn_by_hand_is_left_out_the_others_are_made(api):
    _open(f30.flat_form())
    api.ok("create", page=0, kind="text", rect=[99.5, 134, 299.5, 152])  # drawn over « Prénom »
    items = [{"kind": "text", "rect": list(rect), "name": name, "multiline": multiline}
             for name, kind, multiline, rect in f30.EXPECTED if kind == "text"]
    reply = api.ok("create-many", page=0, items=items)
    assert reply["undo_label"] == f"Créer {len(items) - 1} champs"
    names = sorted(_rects(api))
    assert "Prénom" not in names and len(names) == len(items), names
    rects = list(_rects(api).values())
    assert not [(a, b) for i, a in enumerate(rects) for b in rects[i + 1:]
                if min(a[2], b[2]) - max(a[0], b[0]) > 0.5 and min(a[3], b[3]) - max(a[1], b[1]) > 0.5]


def test_items_on_each_other_make_one_field(api):
    _open(f29.no_field_pdf())
    reply = api.ok("create-many", page=0, items=[{"kind": "text", "rect": [72, 100, 222, 122]},
                                                 {"kind": "text", "rect": [80, 105, 230, 127]},
                                                 {"kind": "checkbox", "rect": [300, 100, 312, 112]}])
    assert reply["undo_label"] == "Créer 2 champs"
    assert sorted(x["kind"] for x in reply["fields"]) == ["checkbox", "text"]


def test_every_item_covered_writes_nothing(api):
    _open(f29.no_field_pdf())
    api.ok("create", page=0, kind="text", rect=[72, 100, 222, 122])
    before = _state()
    status, reply = api.write("create-many", page=0, items=[{"kind": "text", "rect": [72, 100, 222, 122]}])
    assert (status, reply["error"]) == (409, "formprep_covered"), reply
    assert _state() == before
    # a field that only touches the edge (half a point) does not cover
    reply = api.ok("create-many", page=0, items=[{"kind": "text", "rect": [222, 100, 372, 122]}])
    assert reply["undo_label"] == "Créer 1 champ"

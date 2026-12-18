"""Step 30, lot B: what the standard formats leave as it was (recette 30, point 10).

A field whose script is not one of the standard formats keeps the behaviour of
main: the value typed is written as typed. This test is green before step 30 as
after it, so it lives apart from ``test_e30_formprep.py``, whose tests are red on
the code before the step (control of ``clore``).
"""

from __future__ import annotations

import pytest

from fixtures import e30_pdfs as f30
from test_e29_formprep import Api, _open, _widget
from test_e30_formprep import _reopen


@pytest.fixture
def api(make_server):
    return Api(make_server())


def test_any_other_script_stays_ignored_and_the_value_is_written_as_typed(api, tmp_path):
    _open(f30.format_fields())
    field = next(x for x in api.overlay_fields() if x["name"] == "majuscules")
    assert "format" not in field
    status, reply = api.fill(field, "abc 12,5")
    assert status == 200, reply
    doc = _reopen(tmp_path)
    assert _widget(doc, "majuscules").field_value == "abc 12,5"

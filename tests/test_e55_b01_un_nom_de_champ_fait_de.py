"""Step 55, point 11 (50 B05), found by the ergonomics pass of turn 1.

Defect: a field name made only of « filler » characters, which draw nothing (U+3164 HANGUL
FILLER, U+FFA0 HALFWIDTH HANGUL FILLER, U+115F and U+1160 the Hangul fillers, U+2800 BRAILLE
PATTERN BLANK, U+034F COMBINING GRAPHEME JOINER), is not refused by « Tout créer » (create-pages)
nor by the creation of several fields (create-many): the field is created, and its name reads
empty in the list of the fields. The rule of the step keeps only the categories C and Z as
invisible, while these characters are letters (Lo), a symbol (So) or a mark (Mn).

Expected (recipe of step 55, point 11): a name made only of invisible characters is refused, with
the message of ``formprep_name_empty``; any other refusal in 4xx, or the default name (Texte1),
would also be no field with an invisible name.
"""
from __future__ import annotations

import pytest

from app.engine import document
from fixtures import e30_pdfs
from test_e29_formprep import Api
from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401

FILLERS = ["ㅤㅤ", "ﾠ", "ᅟᅠ", "⠀⠀", "͏"]


@pytest.fixture
def api(make_server):
    return Api(make_server())


def _create_pages(api, name: str):
    return api.call("/api/formprep/create-pages", {
        "doc_token": api.fields()["doc_token"], "revision": document.info()["revision"],
        "pages": [{"page": 0, "items": [{"kind": "text", "rect": [10, 10, 100, 30], "name": name}]}]})


def _create_many(api, name: str):
    return api.write("create-many", page=0, items=[{"kind": "text", "rect": [10, 10, 100, 30], "name": name}])


@pytest.mark.parametrize("name", FILLERS, ids=["u3164", "uffa0", "u115f-u1160", "u2800", "u034f"])
@pytest.mark.parametrize("route", [_create_pages, _create_many], ids=["create-pages", "create-many"])
def test_a_name_of_filler_characters_makes_no_field_with_an_invisible_name(api, route, name):
    document.open_bytes(e30_pdfs.blank_page(), name="vierge.pdf")
    assert api.fields()["fields"] == []   # precondition: a page without a field
    status, reply = route(api, name)
    names = [f["name"] for f in api.fields()["fields"]]
    refused = 400 <= status < 500 and names == []
    defaulted = status == 200 and names == ["Texte1"]
    assert refused or defaulted, f"status {status}, fields named {[n.encode('unicode_escape') for n in names]}"

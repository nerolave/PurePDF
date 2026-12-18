"""Step 55, lot C, engine side of point 11 (defect 50 B05).

Defect: a field name made only of invisible characters (U+200B, U+FEFF, any character of the
Unicode category « format ») created a field whose name reads empty or invisible, by « Tout créer »
(create-pages) as by the creation of several fields (create-many).
Expected: such a name is refused with ``formprep_name_empty`` (the page says « Donnez un nom au
champ. »), by one rule: a name needs at least one visible character, a character that is neither a
control, format, private, unassigned nor separator one. A name empty or made only of spaces keeps
its default name (Texte1), as before; the detection never proposes an invisible name.
"""
from __future__ import annotations

import pytest

from app.engine import document, formdetect
from fixtures import e30_pdfs
from test_e29_formprep import Api
from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401

# a sample of the category Cf (format), alone, repeated or mixed with spaces
INVISIBLE = ["​​", "﻿", "‎", "⁠", "­", "‍‌",
             "​  ﻿", "\U000e0001"]
# names empty or made of spaces: the default name, as before step 55
BLANK = ["", "   ", " ", "　", " ", "\u0085"]


@pytest.fixture
def api(make_server):
    return Api(make_server())


def _open(api) -> None:
    document.open_bytes(e30_pdfs.blank_page(), name="vierge.pdf")


def _create_pages(api, name: str):
    return api.call("/api/formprep/create-pages", {
        "doc_token": api.fields()["doc_token"], "revision": document.info()["revision"],
        "pages": [{"page": 0, "items": [{"kind": "text", "rect": [10, 10, 100, 30], "name": name}]}]})


def _create_many(api, name: str):
    return api.write("create-many", page=0, items=[{"kind": "text", "rect": [10, 10, 100, 30], "name": name}])


@pytest.mark.parametrize("name", INVISIBLE)
@pytest.mark.parametrize("route", [_create_pages, _create_many])
def test_an_invisible_name_is_refused_and_nothing_is_made(api, route, name):
    _open(api)
    status, reply = route(api, name)
    assert status == 400 and reply["error"] == "formprep_name_empty", (status, reply)
    assert api.fields()["fields"] == []


@pytest.mark.parametrize("name", BLANK)
@pytest.mark.parametrize("route", [_create_pages, _create_many])
def test_a_name_empty_or_of_spaces_keeps_the_default_name(api, route, name):
    _open(api)
    status, reply = route(api, name)
    assert status == 200, reply
    assert [f["name"] for f in api.fields()["fields"]] == ["Texte1"]


def test_a_visible_name_with_an_invisible_character_is_kept(api):
    _open(api)
    status, reply = _create_many(api, "Nom​")
    assert status == 200, reply
    assert len(api.fields()["fields"]) == 1


@pytest.mark.parametrize("name", INVISIBLE)
def test_a_rename_to_an_invisible_name_is_refused(api, name):
    _open(api)
    xref = api.ok("create", page=0, kind="text", rect=[10, 10, 100, 30], name="Nom")["field"]["xref"]
    status, reply = api.write("props", page=0, xref=xref, props={"name": name})
    assert status == 400 and reply["error"] == "formprep_name_empty", (status, reply)
    assert [f["name"] for f in api.fields()["fields"]] == ["Nom"]


@pytest.mark.parametrize("label", INVISIBLE)
def test_the_detection_proposes_no_invisible_name(label):
    assert formdetect.clean_name(label) == ""
    assert formdetect.clean_name(label + " :") == ""

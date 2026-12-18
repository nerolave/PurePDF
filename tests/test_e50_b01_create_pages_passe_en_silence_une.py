"""Step 50, B01: ``check_create_pages`` caught every ``DocumentError`` of ``check_create_many``,
``invalid_input`` included (an item of a wrong form, an unknown kind, a wrong rectangle, a wrong
page number): the faulty page went to ``skipped``, the others were written, reply 200.

Expected, the rule that closes the category: only a page whose proposals are all covered by a
field since (``formprep_covered``) is left out; any other refusal refuses the whole request,
as ``create-many`` does, and nothing is written (history and fields unchanged)."""
from __future__ import annotations

import pytest

from app.engine import document, formprep
from fixtures import e50_pdfs
from test_e29_formprep import Api

GOOD = {"kind": "checkbox", "rect": [500, 700, 515, 715]}

# (the faulty page entry, the status and the code create-many gives the same faults)
BAD = [
    pytest.param({"page": 1, "items": [{"kind": "star", "rect": [50, 50, 200, 70]}]}, 400, "invalid_input",
                 id="unknown-kind"),
    pytest.param({"page": 1, "items": [{"kind": "text", "rect": [50, 50]}]}, 400, "invalid_input",
                 id="wrong-rect"),
    pytest.param({"page": 1, "items": [{**GOOD, "color": "red"}]}, 400, "invalid_input",
                 id="unknown-key-of-item"),
    pytest.param({"page": 1, "items": ["x"]}, 400, "invalid_input", id="item-not-an-object"),
    pytest.param({"page": 1, "items": "x"}, 400, "invalid_input", id="items-not-a-list"),
    pytest.param({"page": 1}, 400, "invalid_input", id="no-items"),
    pytest.param({"page": "1", "items": [GOOD]}, 400, "invalid_input", id="page-not-an-integer"),
    pytest.param({"page": 9, "items": [GOOD]}, 404, "no_such_page", id="page-out-of-the-document"),
]


@pytest.fixture
def api(make_server):
    return Api(make_server())


@pytest.mark.parametrize("bad, status, code", BAD)
def test_the_engine_refuses_the_whole_list_for_one_faulty_page(bad, status, code):
    document.open_bytes(e50_pdfs.flat_pages(3, blank=()), name="fiches.pdf")
    with document.locked() as doc:
        with pytest.raises(document.DocumentError) as caught:
            formprep.check_create_pages(doc, [{"page": 0, "items": [GOOD]}, bad])
    assert caught.value.code == code and caught.value.status == status


@pytest.mark.parametrize("bad, status, code", BAD)
def test_the_route_refuses_the_whole_request_and_writes_nothing(api, bad, status, code):
    document.open_bytes(e50_pdfs.flat_pages(3, blank=()), name="fiches.pdf")
    token = api.fields()["doc_token"]
    before = document.info()
    # create-many gives the same refusal for the same fault
    many = api.call("/api/formprep/create-many", {"doc_token": token, **bad})
    assert (many[0], many[1].get("error")) == (status, code), many
    reply = api.call("/api/formprep/create-pages", {
        "doc_token": token, "revision": before["revision"],
        "pages": [{"page": 0, "items": [GOOD]}, bad, {"page": 2, "items": [GOOD]}]})
    assert (reply[0], reply[1].get("error")) == (status, code), reply
    after = document.info()
    assert api.fields()["fields"] == []
    assert (after["revision"], after["can_undo"], after["undo_label"], after["modified"]) == \
        (before["revision"], before["can_undo"], before["undo_label"], before["modified"])


def test_only_a_page_covered_since_is_left_out(api):
    """The one refusal that leaves a page out: its proposals all lie on fields of the page."""
    document.open_bytes(e50_pdfs.flat_pages(3, blank=()), name="fiches.pdf")
    api.ok("create", page=1, kind="checkbox", rect=GOOD["rect"])
    status, reply = api.call("/api/formprep/create-pages", {
        "doc_token": api.fields()["doc_token"], "revision": document.info()["revision"],
        "pages": [{"page": 0, "items": [GOOD]}, {"page": 1, "items": [GOOD]}, {"page": 2, "items": [GOOD]}]})
    assert status == 200, reply
    assert reply["pages"] == [0, 2] and reply["skipped"] == [1] and reply["created"] == 2


# Step 50, B04: check_create_pages read the entries before checking their type (``len(items)``
# in the count of the fields, ``page in seen``), and a TypeError became an error 500 without code.
# The rule that closes the category: every value of the body is checked for its type before any
# use, and any value outside the contract is ``invalid_input`` (400); no entry can make a 500.
MISTYPED = [
    pytest.param([{"page": [0], "items": [GOOD]}], id="page-is-a-list"),
    pytest.param([{"page": {"n": 0}, "items": [GOOD]}], id="page-is-an-object"),
    pytest.param([{"page": None, "items": [GOOD]}], id="page-is-null"),
    pytest.param([{"page": 1.0, "items": [GOOD]}], id="page-is-a-float"),
    pytest.param([{"page": True, "items": [GOOD]}], id="page-is-a-boolean"),
    pytest.param([{"page": 0, "items": [GOOD]}, {"page": False, "items": [GOOD]}], id="false-after-page-0"),
    pytest.param([{"page": 0, "items": 5}], id="items-is-a-number"),
    pytest.param([{"page": 0, "items": 1.5}], id="items-is-a-float"),
    pytest.param([{"page": 0, "items": True}], id="items-is-a-boolean"),
    pytest.param([{"page": 0, "items": {"kind": "checkbox"}}], id="items-is-an-object"),
    pytest.param([{"page": 0, "items": "x" * 6000}], id="items-is-a-long-string"),
    pytest.param([{"page": [0], "items": 5}, {"page": 1, "items": [GOOD]}], id="both-wrong"),
    pytest.param([5, {"page": 0, "items": [GOOD]}], id="entry-is-a-number"),
    pytest.param([[0], {"page": 0, "items": [GOOD]}], id="entry-is-a-list"),
]


@pytest.mark.parametrize("pages", MISTYPED)
def test_b04_the_engine_refuses_a_mistyped_entry_as_invalid_input(pages):
    document.open_bytes(e50_pdfs.flat_pages(3, blank=()), name="fiches.pdf")
    with document.locked() as doc:
        with pytest.raises(document.DocumentError) as caught:
            formprep.check_create_pages(doc, pages)
    assert (caught.value.code, caught.value.status) == ("invalid_input", 400)


@pytest.mark.parametrize("pages", MISTYPED)
def test_b04_the_route_refuses_a_mistyped_entry_in_400_and_writes_nothing(api, pages):
    document.open_bytes(e50_pdfs.flat_pages(3, blank=()), name="fiches.pdf")
    before = document.info()
    reply = api.call("/api/formprep/create-pages", {
        "doc_token": api.fields()["doc_token"], "revision": before["revision"], "pages": pages})
    assert (reply[0], reply[1].get("error")) == (400, "invalid_input"), reply
    assert api.fields()["fields"] == [] and document.info()["revision"] == before["revision"]


@pytest.mark.parametrize("value", ["abc", "1.5", "true", "", "%201", "1_0", "%D9%A1",
                                   pytest.param("9" * 5000, id="5000-digits")])
def test_b04_detect_refuses_a_page_that_is_not_an_integer_as_invalid_input(api, value):
    document.open_bytes(e50_pdfs.flat_pages(3, blank=()), name="fiches.pdf")
    reply = api.call(f"/api/formprep/detect?page={value}")
    assert (reply[0], reply[1].get("error")) == (400, "invalid_input"), reply


@pytest.mark.parametrize("value, page", [("1", 1), ("-1", None), ("3", None)])
def test_b04_detect_still_reads_an_integer_page(api, value, page):
    document.open_bytes(e50_pdfs.flat_pages(3, blank=()), name="fiches.pdf")
    reply = api.call(f"/api/formprep/detect?page={value}")
    if page is None:
        assert (reply[0], reply[1].get("error")) == (404, "no_such_page"), reply
    else:
        assert reply[0] == 200 and reply[1]["page"] == page, reply

"""Step 50, engine and routes: the required fields, the detection of one page and the creation
of the proposals of every page in one step of the history (recette 50, points 1 to 3 and 5 to 8)."""
from __future__ import annotations

import time

import pytest

from app.engine import document, formdetect, formprep
from fixtures import e30_pdfs, e50_pdfs
from test_e29_formprep import Api


@pytest.fixture
def api(make_server):
    return Api(make_server())


def _get(api, path: str) -> dict:
    status, reply = api.call(path)
    assert status == 200, (path, status, reply)
    return reply


def _detect_all(api, pages: int) -> list[dict]:
    return [_get(api, f"/api/formprep/detect?page={n}") for n in range(pages)]


def _body(detections: list[dict]) -> list[dict]:
    return [{"page": d["page"], "items": [
        {"kind": p["kind"], "rect": p["rect"], "name": p["name"],
         **({"multiline": p["multiline"]} if p["kind"] == "text" else {})} for p in d["proposals"]]}
        for d in detections if d["proposals"]]


# ---- required --------------------------------------------------------------------------------

def test_required_lists_the_widgets_of_required_fields_with_the_keys_of_the_fields(api):
    document.open_bytes(e50_pdfs.required_form(), name="obligatoires.pdf")
    reply = _get(api, "/api/formprep/required")
    fields = api.overlay_fields()
    names = sorted({f["name"] for f in fields if f"{f['page']}:{f['xref']}" in reply["keys"]})
    assert names == sorted(e50_pdfs.REQUIRED)
    # both buttons of the radio group carry the flag of their parent field
    radios = [f for f in fields if f["name"] == "reponse"]
    assert len(radios) == 2 and all(f"{f['page']}:{f['xref']}" in reply["keys"] for f in radios)
    assert reply["doc_token"] == api.fields()["doc_token"]


def test_required_is_empty_for_a_form_without_required_field_and_follows_preparer(api):
    from fixtures import e03_pdfs
    document.open_bytes(e03_pdfs.form_pdf(), name="formulaire.pdf")
    assert _get(api, "/api/formprep/required")["keys"] == []
    nom = api.field("nom")
    api.ok("props", page=nom["page"], xref=nom["xref"], props={"required": True})
    assert _get(api, "/api/formprep/required")["keys"] == [f"{nom['page']}:{nom['xref']}"]


def test_required_reads_nothing_and_changes_nothing(api):
    document.open_bytes(e50_pdfs.required_form(), name="obligatoires.pdf")
    before = document.info()
    _get(api, "/api/formprep/required")
    after = document.info()
    assert (after["revision"], after["modified"], after["can_undo"]) == \
        (before["revision"], before["modified"], before["can_undo"])


# ---- detection of one page -----------------------------------------------------------------

def test_detect_of_one_page_is_the_item_of_the_whole_detection(api):
    document.open_bytes(e30_pdfs.mixed_pages(), name="mixte.pdf")
    whole = _get(api, "/api/formprep/detect")
    assert _detect_all(api, 3) == whole["pages"]


def test_detect_of_a_page_out_of_the_document_is_refused(api):
    document.open_bytes(e30_pdfs.flat_form(), name="fiche.pdf")
    status, _reply = api.call("/api/formprep/detect?page=4")
    assert status >= 400


def test_a_page_the_detection_cannot_read_says_unreadable(monkeypatch):
    document.open_bytes(e30_pdfs.flat_form(), name="fiche.pdf")

    def broken(page):
        raise RuntimeError("broken page")
    monkeypatch.setattr(formdetect, "detect_page", broken)
    with document.locked() as doc:
        assert formdetect.detect_one(doc, 0) == {"page": 0, "proposals": [], "none": "unreadable"}


# ---- create-pages ----------------------------------------------------------------------------

def test_create_pages_makes_every_page_in_one_step_with_unique_names(api):
    document.open_bytes(e50_pdfs.flat_pages(4, blank=(2,)), name="fiches.pdf")
    detections = _detect_all(api, 4)
    token = api.fields()["doc_token"]
    revision = document.info()["revision"]
    status, reply = api.call("/api/formprep/create-pages", {
        "doc_token": token, "revision": revision, "pages": _body(detections)})
    assert status == 200, reply
    made = 3 * e50_pdfs.PROPOSALS_PER_PAGE
    assert reply["created"] == made and reply["pages"] == [0, 1, 3] and reply["skipped"] == []
    assert reply["undo_label"] == f"Créer {made} champs sur 3 pages"
    names = [f["name"] for f in api.fields()["fields"]]
    assert len(names) == made and len(set(names)) == made
    # one Annuler takes every field back
    status, _ = api.call("/api/document/undo", {})
    assert status == 200
    assert api.fields()["fields"] == []


def test_create_pages_names_are_unique_against_the_fields_already_there(api):
    document.open_bytes(e30_pdfs.flat_form_20(), name="fiches.pdf")
    # a field « Nom » already lies on page 3, away from every proposal
    api.ok("create", page=3, kind="text", rect=[400, 760, 560, 780], name="Nom")
    detections = _detect_all(api, 2)
    token = api.fields()["doc_token"]
    status, reply = api.call("/api/formprep/create-pages", {
        "doc_token": token, "revision": document.info()["revision"], "pages": _body(detections)})
    assert status == 200, reply
    names = [f["name"] for f in api.fields()["fields"]]
    assert len(names) == len(set(names)), names
    assert {"Nom", "Nom2", "Nom3"} <= set(names)


def test_a_page_whose_proposals_are_all_covered_is_skipped_the_others_made(api):
    document.open_bytes(e50_pdfs.flat_pages(2, blank=()), name="fiches.pdf")
    detections = _detect_all(api, 2)
    # page 0: every proposal covered by a field drawn since the detection
    for p in detections[0]["proposals"]:
        api.ok("create", page=0, kind="text", rect=p["rect"])
    status, reply = api.call("/api/formprep/create-pages", {
        "doc_token": api.fields()["doc_token"], "revision": document.info()["revision"],
        "pages": _body(detections)})
    assert status == 200, reply
    assert reply["pages"] == [1] and reply["skipped"] == [0]
    assert reply["created"] == e50_pdfs.PROPOSALS_PER_PAGE


@pytest.mark.parametrize("change", ["operation", "undo"])
def test_a_document_changed_since_the_detection_refuses_and_creates_nothing(api, change):
    document.open_bytes(e50_pdfs.flat_pages(3, blank=()), name="fiches.pdf")
    api.ok("create", page=2, kind="text", rect=[400, 760, 560, 780])
    token = api.fields()["doc_token"]
    revision = document.info()["revision"]
    detections = _detect_all(api, 3)
    if change == "operation":
        api.ok("create", page=2, kind="text", rect=[400, 720, 560, 740])
    else:
        assert api.call("/api/document/undo", {})[0] == 200
    before = api.fields()["fields"]
    label = document.info()["undo_label"]
    status, reply = api.call("/api/formprep/create-pages", {
        "doc_token": token, "revision": revision, "pages": _body(detections)})
    assert status == 409 and reply["error"] == "stale_document", reply
    assert api.fields()["fields"] == before
    assert document.info()["undo_label"] == label


def test_create_pages_refuses_a_bad_body_and_writes_nothing(api):
    document.open_bytes(e30_pdfs.flat_form(), name="fiche.pdf")
    token = api.fields()["doc_token"]
    revision = document.info()["revision"]
    for pages in (None, [], [{"page": 0}], [{"page": 0, "items": [], "x": 1}], "x"):
        status, reply = api.call("/api/formprep/create-pages",
                                 {"doc_token": token, "revision": revision, "pages": pages})
        # a page without items is a wrong body too, never a page left out (B01)
        assert status == 400 and reply["error"] == "invalid_input", (pages, status, reply)
    status, reply = api.call("/api/formprep/create-pages", {"doc_token": token, "pages": [
        {"page": 0, "items": [{"kind": "text", "rect": [50, 50, 200, 70]}]}]})
    assert status == 400 and reply["error"] == "invalid_input"
    assert api.fields()["fields"] == []


def test_create_pages_on_27_pages_takes_less_than_five_seconds(api):
    """Point 8: the creation alone, after the detection, on 27 pages and several hundred fields."""
    document.open_bytes(e50_pdfs.flat_pages(27, blank=(5, 17)), name="fiches.pdf")
    body = _body(_detect_all(api, 27))
    count = sum(len(p["items"]) for p in body)
    assert count == 25 * e50_pdfs.PROPOSALS_PER_PAGE  # 225 fields
    token = api.fields()["doc_token"]
    revision = document.info()["revision"]
    start = time.perf_counter()
    status, reply = api.call("/api/formprep/create-pages",
                             {"doc_token": token, "revision": revision, "pages": body})
    took = time.perf_counter() - start
    assert status == 200, reply
    assert reply["created"] == count and len(reply["pages"]) == 25
    assert took < 5.0, f"create-pages took {took:.2f} s"
    print(f"create-pages: {count} fields on 25 pages in {took:.2f} s")


def test_check_create_pages_of_the_engine_counts_the_pages_left_out():
    document.open_bytes(e50_pdfs.flat_pages(3, blank=()), name="fiches.pdf")
    item = {"kind": "checkbox", "rect": [500, 700, 515, 715]}
    with document.locked() as doc:
        formprep.create(doc, page=1, kind="checkbox", rect=tuple(item["rect"]), group=None)
        args = formprep.check_create_pages(doc, [{"page": 0, "items": [item]}, {"page": 1, "items": [item]}])
    # only a page covered by a field since is left out; a page out of the document refuses all (B01)
    assert [p["page"] for p in args["pages"]] == [0] and args["skipped"] == [1]
    assert args["label"] == "Créer 1 champ sur 1 page"
    with pytest.raises(document.DocumentError):
        with document.locked() as doc:
            formprep.check_create_pages(doc, [{"page": 0, "items": [item]}, {"page": 9, "items": [item]}])
    with pytest.raises(document.DocumentError):
        with document.locked() as doc:
            formprep.check_create_pages(doc, [{"page": 0, "items": [item]}, {"page": 0, "items": [item]}])

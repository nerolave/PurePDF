"""Step 30, lot B: « Détecter les champs », the engine and its route (recette 30, points 1 to 5).

Through the real route ``GET /api/formprep/detect`` (``make_server``, the launch
token), on the PDF files of ``fixtures/e30_pdfs.py`` made as another software
would make them. Rectangles are compared on screen (``page.rotation_matrix``),
where the fixtures give them. A precondition raises RuntimeError, never AssertionError.
"""

from __future__ import annotations

import time

import pymupdf
import pytest

from app.engine import document
from fixtures import e30_pdfs as f
from test_e29_formprep import Api, _open, _undo_names


@pytest.fixture
def api(make_server):
    return Api(make_server())


def _detect(api) -> dict:
    status, reply = api.call("/api/formprep/detect")
    assert status == 200, reply
    return reply


def _shown(page_no: int, rect) -> pymupdf.Rect:
    return pymupdf.Rect(rect) * document._s.doc[page_no].rotation_matrix


def _overlap(a: pymupdf.Rect, b: pymupdf.Rect) -> bool:
    return min(a.x1, b.x1) - max(a.x0, b.x0) > 0.5 and min(a.y1, b.y1) - max(a.y0, b.y0) > 0.5


def _check_flat_page(reply: dict, page_no: int) -> None:
    page = reply["pages"][page_no]
    assert page["page"] == page_no and page["none"] is None
    got = [(p["name"], p["kind"], p["multiline"], _shown(page_no, p["rect"])) for p in page["proposals"]]
    assert [g[:3] for g in got] == [e[:3] for e in f.EXPECTED]
    for (name, _k, _m, rect), expected in zip(got, f.EXPECTED):
        assert list(rect) == pytest.approx(expected[3], abs=3), name
    for name, trap in f.TRAPS:
        assert not any(_overlap(g[3], pymupdf.Rect(trap)) for g in got), name


def test_each_zone_of_the_flat_form_is_proposed_and_named_after_its_label(api):
    _open(f.flat_form())
    reply = _detect(api)
    assert reply["total"] == len(f.EXPECTED) and len(reply["pages"]) == 1
    _check_flat_page(reply, 0)


@pytest.mark.parametrize("rotation", [90, 180, 270])
def test_a_turned_page_gives_the_same_proposals_on_screen(api, rotation):
    _open(f.turned_form(rotation))
    if document._s.doc[0].rotation != rotation:
        raise RuntimeError("the fixture is not turned")
    reply = _detect(api)
    _check_flat_page(reply, 0)
    # the answer is in points of the unrotated page
    box = pymupdf.Rect(document._s.doc[0].rect) * document._s.doc[0].derotation_matrix
    assert all(pymupdf.Rect(p["rect"]) in box for p in reply["pages"][0]["proposals"])


def test_a_scanned_page_and_a_blank_page_say_why_nothing_is_proposed(api):
    _open(f.mixed_pages())
    reply = _detect(api)
    assert [(p["page"], len(p["proposals"]), p["none"]) for p in reply["pages"]] == \
        [(0, len(f.EXPECTED), None), (1, 0, "scan"), (2, 0, "empty")]
    assert reply["total"] == len(f.EXPECTED)


def test_no_proposal_overlaps_a_field_nor_another_proposal(api):
    _open(f.format_fields())
    reply = _detect(api)
    proposals = reply["pages"][0]["proposals"]
    assert [(p["name"], p["kind"]) for p in proposals] == [("Libre", "text")]
    _open(f.flat_form_20())
    reply = _detect(api)
    for page in reply["pages"]:
        rects = [pymupdf.Rect(p["rect"]) for p in page["proposals"]]
        assert not any(_overlap(a, b) for i, a in enumerate(rects) for b in rects[i + 1:]), page["page"]


def test_detection_writes_nothing(api):
    _open(f.flat_form())
    api.ok("create", page=0, kind="text", rect=[400, 700, 550, 722])
    info = document.info()
    before = (_undo_names(), info["revision"], info["modified"], document._snapshot(document._s.doc))
    reply = _detect(api)
    assert reply["total"] == len(f.EXPECTED)
    info = document.info()
    assert (_undo_names(), info["revision"], info["modified"], document._snapshot(document._s.doc)) == before


def test_detection_of_twenty_pages_takes_less_than_three_seconds(api, capsys):
    _open(f.flat_form_20())
    _detect(api)  # the first call loads the fonts of the pages
    start = time.perf_counter()
    reply = _detect(api)
    took = time.perf_counter() - start
    with capsys.disabled():
        print(f"\n[e30 point 4] detection of 20 pages: {took:.3f} s, {reply['total']} proposals")
    assert reply["total"] == 20 * len(f.EXPECTED)
    assert took < 3.0


def test_a_name_follows_point_3_and_creating_every_proposal_is_one_step(api):
    from app.engine import formdetect  # noqa: PLC0415  the module of step 30

    assert formdetect.clean_name("Date de naissance :  ") == "Date de naissance"
    assert formdetect.clean_name("N° de dossier.") == "N° de dossier"
    assert formdetect.clean_name("Nom :") == "Nom"
    assert formdetect.clean_name("a" * 50 + " :") == "a" * 40
    assert formdetect.clean_name(" : ") == ""
    _open(f.flat_form())
    api.ok("create", page=0, kind="text", rect=[400, 700, 550, 722], name="Nom")
    proposals = _detect(api)["pages"][0]["proposals"]
    items = [{"kind": p["kind"], "rect": p["rect"], "name": p["name"], "multiline": p["multiline"]}
             if p["kind"] == "text" else {"kind": p["kind"], "rect": p["rect"], "name": p["name"]}
             for p in proposals]
    reply = api.ok("create-many", page=0, items=items)
    assert reply["undo_label"] == f"Créer {len(items)} champs"
    names = [x["name"] for x in reply["fields"]]
    assert names == ["Nom2"] + [e[0] for e in f.EXPECTED[1:]]
    assert [x["props"].get("multiline") for x in reply["fields"] if x["kind"] == "text"] == \
        [e[2] for e in f.EXPECTED if e[1] == "text"]
    # created fields are fields: nothing more to propose but where none is
    assert _detect(api)["total"] == 0

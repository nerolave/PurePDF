"""Step 08, point 26, engine and routes of the tool "Cocher" (no interface).

A click near a box only drawn (round or square, found by page.get_drawings()) sets a
vector mark centered on it within 1 point and sized to it: a filled dot in a round
box, a tick or a cross in a square one; with no box near the click, the mark is at
the click with the default size. The mark is read back in get_drawings(); no
annotation nor field is added; one Ctrl+Z (document.undo) removes it; the page
turned by 90 degrees works the same; the inputs of the routes are refused in a
coded error, never a 500, and leave the document unchanged.
"""

from __future__ import annotations

import json
import math
import urllib.error
import urllib.request

import pymupdf
import pytest

from app.engine import cocher, document
from app.engine.document import DocumentError
from fixtures import e08_cocher_pdfs as f


def _open(rotation=0):
    document.open_bytes(f.form_pdf(rotation), name="nature.pdf")


def _find(page, x, y, mark="coche"):
    with document.locked() as doc:
        return cocher.find(doc, page, x, y, mark)


def _write(page, marks):
    with document.locked() as doc:
        args = cocher.check_marks(doc, page, marks)
        document.apply("tick_boxes", lambda d: cocher.write_marks(d, **args), label="Cochage")


def _drawings(page):
    with document.locked() as doc:
        return cocher.marks_on(doc, page)


def _new_marks(page, before):
    seen = {(d["type"], tuple(round(v, 2) for v in d["rect"])) for d in before}
    return [d for d in _drawings(page) if (d["type"], tuple(round(v, 2) for v in d["rect"])) not in seen]


def _centre(d):
    r = d["rect"]
    return (r[0] + r[2]) / 2, (r[1] + r[3]) / 2


def _all_marks_union(marks):
    x0 = min(m["rect"][0] for m in marks)
    y0 = min(m["rect"][1] for m in marks)
    x1 = max(m["rect"][2] for m in marks)
    y1 = max(m["rect"][3] for m in marks)
    return (x0 + x1) / 2, (y0 + y1) / 2, x1 - x0, y1 - y0


def _counts():
    with document.locked() as doc:
        annots = sum(len(list(p.annots())) for p in doc)
        widgets = sum(len(list(p.widgets())) for p in doc)
        return annots, widgets


@pytest.mark.parametrize("rotation", [0, 90])
@pytest.mark.parametrize("page_no", [0, 1])
@pytest.mark.parametrize("square_mark", ["coche", "croix"])
def test_each_box_gets_a_mark_centered_within_one_point(rotation, page_no, square_mark):
    _open(rotation)
    assert _counts() == (0, 0)
    for kind, (cx, cy), side in f.BOXES[page_no]:
        # a click a little beside the box (3 points right, 2 below) finds it
        found = _find(page_no, cx + side / 2 + 3, cy + 2, square_mark)
        assert found["shape"] is not None and found["shape"]["kind"] == kind
        assert abs(found["x"] - cx) <= 1 and abs(found["y"] - cy) <= 1
        assert abs(found["side"] - side) <= 1.5
        assert found["mark"] == ("point" if kind == "circle" else square_mark)
        before = _drawings(page_no)
        _write(page_no, [{"x": found["x"], "y": found["y"], "side": found["side"], "mark": found["mark"]}])
        new = _new_marks(page_no, before)
        assert new, "the mark is not read back in get_drawings()"
        mx, my, w, h = _all_marks_union(new)
        assert abs(mx - cx) <= 1 and abs(my - cy) <= 1, (mx, my, cx, cy)
        # sized to the box: inside it, and not a speck
        assert 0.4 * side <= max(w, h) <= side, (w, h, side)
        if kind == "circle":
            assert [d["type"] for d in new] == ["f"] and "c" in new[0]["ops"]
        else:
            assert all(d["type"] == "s" for d in new)
            ops = [op for d in new for op in d["ops"]]
            assert ops == ["l", "l"], ops
    assert _counts() == (0, 0), "an annotation or a field was added"


def test_the_written_mark_is_never_taken_for_a_box():
    _open()
    cx, cy = f.BOXES[0][0][1]
    found = _find(0, cx, cy)
    _write(0, [{"x": found["x"], "y": found["y"], "side": found["side"], "mark": found["mark"]}])
    again = _find(0, cx, cy)
    assert again["shape"]["kind"] == "circle" and abs(again["side"] - 12) <= 1.5


def test_a_click_far_from_any_box_sets_the_mark_at_the_click_with_the_default_size():
    _open()
    found = _find(2, 300.0, 400.0, "croix")
    assert found["shape"] is None
    assert (found["x"], found["y"], found["side"], found["mark"]) == (300.0, 400.0, cocher.DEFAULT_SIDE, "croix")
    # beyond the radius from a box: not found either
    cx, cy = f.BOXES[1][0][1]
    assert _find(1, cx, cy + 5.5 + cocher.SEARCH_RADIUS + 2)["shape"] is None
    before = _drawings(2)
    _write(2, [{"x": 300.0, "y": 400.0, "side": found["side"], "mark": "croix"}])
    mx, my, w, h = _all_marks_union(_new_marks(2, before))
    assert abs(mx - 300) <= 1 and abs(my - 400) <= 1 and 5 <= w <= 10
    assert _counts() == (0, 0)


def test_the_nearest_box_is_chosen_and_the_large_frame_is_not_a_box():
    _open()
    shapes = [s["kind"] for s in cocher.shapes(document._require(), 1)]
    assert shapes == ["square"] * 3
    mid = (f.BOXES[1][1][1][0] + 2, 200.0)
    assert abs(_find(1, *mid)["x"] - f.BOXES[1][1][1][0]) <= 1


def test_the_tick_reads_upright_on_a_rotated_page():
    """On a page turned by 90 degrees, the long stroke of the tick rises to the right as displayed."""
    _open(90)
    cx, cy = f.BOXES[1][0][1]
    before = _drawings(1)
    _write(1, [{"x": cx, "y": cy, "side": 11.0, "mark": "coche"}])
    with document.locked() as doc:
        pg = doc[1]
        paths = [p for p in pg.get_drawings() if p["type"] == "s" and len(p["items"]) == 2]
        assert paths
        items = paths[-1]["items"]
        a, b = items[1][1] * pg.rotation_matrix, items[1][2] * pg.rotation_matrix
    assert b.x > a.x and b.y < a.y, (a, b)
    assert _new_marks(1, before)


def test_one_undo_removes_every_mark_and_redo_puts_them_back():
    _open()
    before = _drawings(0)
    marks = []
    for _kind, (cx, cy), side in f.BOXES[0]:
        marks.append({"x": cx, "y": cy, "side": side, "mark": "point"})
    _write(0, marks)
    assert len(_new_marks(0, before)) == 3
    assert document.info()["undo_label"] == "Cochage"
    document.undo()
    assert _new_marks(0, before) == []
    document.redo()
    assert len(_new_marks(0, before)) == 3


@pytest.mark.parametrize("bad, code", [
    ({"page": "0", "x": 10, "y": 10, "mark": "coche"}, "invalid_input"),
    ({"page": True, "x": 10, "y": 10, "mark": "coche"}, "invalid_input"),
    ({"page": 99, "x": 10, "y": 10, "mark": "coche"}, "no_such_page"),
    ({"page": 0, "x": 10 ** 400, "y": 10, "mark": "coche"}, "invalid_input"),
    ({"page": 0, "x": float("nan"), "y": 10, "mark": "coche"}, "invalid_input"),
    ({"page": 0, "x": 10, "y": "10", "mark": "coche"}, "invalid_input"),
    ({"page": 0, "x": -50, "y": 10, "mark": "coche"}, "out_of_page"),
    ({"page": 0, "x": 10, "y": 1e9, "mark": "coche"}, "out_of_page"),
    ({"page": 0, "x": 10, "y": 10, "mark": "point"}, "bad_mark"),
    ({"page": 0, "x": 10, "y": 10, "mark": None}, "bad_mark"),
])
def test_find_refuses_bad_inputs(bad, code):
    _open()
    with pytest.raises(DocumentError) as err:
        _find(bad["page"], bad["x"], bad["y"], bad["mark"])
    assert err.value.code == code


@pytest.mark.parametrize("marks, code", [
    ([], "invalid_input"),
    ("coche", "invalid_input"),
    ([5], "invalid_input"),
    ([{"x": 10, "y": 10, "side": 10, "mark": "rond"}], "bad_mark"),
    ([{"x": 10, "y": 10, "side": 1e300, "mark": "coche"}], "side_out_of_range"),
    ([{"x": 10, "y": 10, "side": 2, "mark": "coche"}], "side_out_of_range"),
    ([{"x": 10, "y": 10, "side": float("inf"), "mark": "coche"}], "invalid_input"),
    ([{"x": 10, "y": 10000, "side": 10, "mark": "coche"}], "out_of_page"),
    ([{"x": 10, "y": 10, "side": 10, "mark": "coche"}] * (cocher.MAX_MARKS + 1), "too_many_marks"),
])
def test_write_refuses_bad_marks_without_any_change(marks, code):
    _open()
    rev = document.info()["revision"]
    with pytest.raises(DocumentError) as err:
        with document.locked() as doc:
            cocher.check_marks(doc, 0, marks)
    assert err.value.code == code
    assert document.info()["revision"] == rev and not document.info()["can_undo"]


def _post(server, path, body):
    data = body if isinstance(body, bytes) else json.dumps(body).encode()
    req = urllib.request.Request(server.url + path, data=data, method="POST",
                                 headers={**server.headers(), "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, json.load(r)
    except urllib.error.HTTPError as e:
        return e.code, json.load(e)


@pytest.mark.parametrize("path, body", [
    ("/api/cocher/find", {"page": 0, "x": "1e999", "y": 1, "mark": "coche"}),
    ("/api/cocher/find", b'{"page": 0, "x": 1e999, "y": 1, "mark": "coche"}'),
    ("/api/cocher/find", b'{"page": 0, "x": 1' + b"0" * 400 + b', "y": 1, "mark": "coche"}'),
    ("/api/cocher/find", b'[1, 2]'),
    ("/api/cocher/find", b'{"page": 0, "x": 1, "y": 1, "mark": "\\ud800"}'),
    ("/api/cocher/write", {"page": 0, "marks": [{"x": 1, "y": 1, "side": 10, "mark": "rond"}]}),
    ("/api/cocher/write", {"page": 2 ** 70, "marks": []}),
    ("/api/cocher/write", b'{"page": 0, "marks": [{"x": 1, "y": 1, "side": NaN, "mark": "coche"}]}'),
])
def test_the_routes_refuse_in_a_coded_error_never_a_500(make_server, path, body):
    server = make_server()
    _open()
    status, reply = _post(server, path, body)
    assert 400 <= status < 500, (status, reply)
    assert reply.get("error"), reply
    assert not document.info()["can_undo"]


def test_the_routes_find_write_and_read_back(make_server):
    server = make_server()
    _open(90)
    kind, (cx, cy), side = f.BOXES[1][2]
    status, found = _post(server, "/api/cocher/find", {"page": 1, "x": cx + 4, "y": cy - 3, "mark": "croix"})
    assert status == 200 and found["shape"]["kind"] == kind
    status, info = _post(server, "/api/cocher/write", {"page": 1, "marks": [
        {"x": found["x"], "y": found["y"], "side": found["side"], "mark": found["mark"]}]})
    assert status == 200 and info["undo_label"] == "Cochage d'une case"
    req = urllib.request.Request(server.url + "/api/cocher/drawings/1", headers=server.headers())
    with urllib.request.urlopen(req, timeout=10) as r:
        drawn = json.load(r)["drawings"]
    crosses = [d for d in drawn if d["type"] == "s" and d["kind"] is None]
    assert crosses and all(math.hypot(_centre(d)[0] - cx, _centre(d)[1] - cy) <= 1 for d in crosses)
    assert _counts() == (0, 0)


def test_no_document_is_refused():
    with pytest.raises(DocumentError):
        _find(0, 1, 1)

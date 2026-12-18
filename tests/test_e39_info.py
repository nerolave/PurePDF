"""Step 39, points 1 to 3: ``document.info()`` describes the pages once per revision.

Each case warms the kept description first (a call of ``info()``), changes the document by
one path, then compares the pages ``info()`` gives with a description the test computes
itself from the open document (``fresh``): a description kept for a state gone would differ.
"""

from __future__ import annotations

from collections import Counter
from pathlib import Path

import pymupdf
import pytest

from app.engine import document, pages

ROOT = Path(__file__).resolve().parents[1]
SIZES = [(595, 842), (842, 595), (400, 600), (300, 300)]


def _pdf(sizes=SIZES) -> bytes:
    doc = pymupdf.open()
    for n, (w, h) in enumerate(sizes):
        doc.new_page(width=w, height=h).insert_text((40, 60), f"page {n}", fontsize=14)
    data = doc.tobytes()
    doc.close()
    return data


def fresh() -> list:
    """The pages of the open document, described by the test from the document itself."""
    with document.locked() as doc:
        out = []
        for page in doc:
            m = page.derotation_matrix
            out.append({"width": page.rect.width, "height": page.rect.height,
                        "rotation": page.rotation, "derotation": [m.a, m.b, m.c, m.d, m.e, m.f]})
        return out


def described() -> list:
    return document.info()["pages"]


@pytest.fixture(autouse=True)
def opened():
    document.open_bytes(_pdf(), name="e39.pdf", discard=True)
    yield
    document.close()


@pytest.fixture
def loads(monkeypatch):
    """Counter of the pages loaded (``Document.load_page``, which ``doc[n]`` and ``for page in
    doc`` call), by page number."""
    counts: Counter = Counter()
    real = pymupdf.Document.load_page

    def counting(self, *args, **kwargs):
        counts[args[0] if args else kwargs.get("page_id", 0)] += 1
        return real(self, *args, **kwargs)

    monkeypatch.setattr(pymupdf.Document, "load_page", counting)
    return counts


# ---- point 1 ----------------------------------------------------------------------------

def test_ten_calls_load_each_page_once_at_most(loads):
    for _ in range(10):
        info = document.info()
    assert info["page_count"] == len(SIZES)
    assert all(n <= 1 for n in loads.values()), dict(loads)


def test_ten_calls_after_an_operation_load_each_page_once_at_most(loads):
    document.apply("rotate", lambda d: d[1].set_rotation(90))
    loads.clear()
    for _ in range(10):
        document.info()
    assert all(n <= 1 for n in loads.values()), dict(loads)
    assert described() == fresh()


# ---- point 2, case by case ------------------------------------------------------------------

def test_after_opening():
    assert described() == fresh()
    document.open_bytes(_pdf(list(reversed(SIZES))), name="other.pdf", discard=True)
    assert described() == fresh()
    assert described()[0]["width"] == 300


def test_after_rotation():
    described()
    pages.rotate([0, 2], 90)
    assert described() == fresh()
    assert [p["rotation"] for p in described()] == [90, 0, 90, 0]


def test_after_deletion():
    described()
    pages.delete([1])
    assert described() == fresh()
    assert len(described()) == len(SIZES) - 1


def test_after_move():
    described()
    pages.move([3], 0)
    assert described() == fresh()
    assert (described()[0]["width"], described()[0]["height"]) == (300, 300)


def test_after_insertion():
    described()
    pages.insert([(_pdf([(200, 100)]), "added.pdf")], None, 0)
    assert described() == fresh()
    assert len(described()) == len(SIZES) + 1


def test_after_a_refused_operation():
    described()

    def turn_then_fail(doc):
        doc[0].set_rotation(270)
        doc.delete_page(1)
        raise RuntimeError("refused")

    with pytest.raises(document.OperationFailed):
        document.apply("fail", turn_then_fail)
    assert described() == fresh()
    assert len(described()) == len(SIZES) and described()[0]["rotation"] == 0


def test_after_undo_and_redo():
    pages.rotate([0], 90)
    described()
    document.undo()
    assert described() == fresh()
    assert described()[0]["rotation"] == 0
    document.redo()
    assert described() == fresh()
    assert described()[0]["rotation"] == 90


def test_after_save(tmp_path):
    pages.rotate([3], 180)
    before = described()
    info = document.save(str(tmp_path / "saved.pdf"))
    assert info["pages"] == fresh() == before
    assert described() == fresh()


def test_after_closing_then_another_document():
    described()
    document.close()
    assert document.info() == {"open": False}
    document.open_bytes(_pdf([(100, 700), (700, 100)]), name="next.pdf", discard=True)
    assert described() == fresh()
    assert len(described()) == 2


def test_a_call_from_the_function_of_apply_gives_the_state_of_the_moment():
    described()
    seen = []

    def change(doc):
        seen.append(described())
        doc[0].set_rotation(90)
        seen.append(described())
        doc.delete_page(3)
        seen.append(described())
        seen.append(fresh())

    document.apply("change", change)
    assert seen[0][0]["rotation"] == 0
    assert seen[1][0]["rotation"] == 90 and len(seen[1]) == len(SIZES)
    assert len(seen[2]) == len(SIZES) - 1
    assert seen[2] == seen[3]
    assert described() == fresh()


def test_the_description_given_cannot_change_the_one_kept():
    first = described()
    first[0]["width"] = -1
    first[0]["derotation"][0] = 99
    first.append({"width": 0})
    assert described() == fresh()


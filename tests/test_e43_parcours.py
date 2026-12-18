"""Step 43, point 4, and the cost part of point 6: on a made form of 30 pages and 1 500 widgets
with the flag, a walk over the pages after the opening takes at most a fifth of the same walk on
the file as it is, both measured here (median of 3); settling it takes less than five walks of
the file as it is; and the walk keeps its cost after an undo, a redo and a refused operation.

No absolute duration: the computer is shared with other steps being built, only ratios of two
measures taken one after the other in this very test are asserted, each retried up to three
times (``e43_pdfs.holds_once_in_three``): it fails only when every try misses.
"""

from __future__ import annotations

import statistics
import time

import pytest

from app.engine import document
from fixtures import e43_pdfs

DATA = e43_pdfs.big_form()


def _walk_ms() -> float:
    times = []
    for _ in range(3):
        with document.locked() as doc:
            t = time.perf_counter()
            e43_pdfs.walk(doc)
            times.append((time.perf_counter() - t) * 1000)
    return statistics.median(times)


def _as_it_is_walk() -> float:
    document.close()
    with e43_pdfs.world(False):  # the whole world, the walks measured in it
        document.open_bytes(DATA, name="grand.pdf")
        walk = _walk_ms()
        e43_pdfs.check_world()
    document.close()
    return walk


def test_the_form_has_the_size_the_recipe_names():
    import pymupdf
    with pymupdf.open(stream=DATA, filetype="pdf") as doc:
        assert doc.page_count == 30
        assert sum(len(list(p.widgets())) for p in doc) == 1500
        assert e43_pdfs.flag_of(doc) is True


def test_a_walk_after_the_opening_costs_a_fifth_at_most(monkeypatch):
    spent = []
    real = document._freeze

    def timed(doc):
        t = time.perf_counter()
        real(doc)
        spent.append((time.perf_counter() - t) * 1000)

    monkeypatch.setattr(document, "_freeze", timed)

    def measure():
        before = _as_it_is_walk()
        spent.clear()
        document.open_bytes(DATA, name="grand.pdf")
        after = _walk_ms()
        assert len(spent) == 1  # precondition: settled once, at this opening
        return after <= before / 5 and spent[0] < 5 * before, (
            f"walk {after:.1f} ms settled against {before:.1f} ms as it is, "
            f"settling {spent[0]:.1f} ms")

    e43_pdfs.holds_once_in_three(measure)


def _refused(doc):
    raise RuntimeError("refused on purpose")


@pytest.mark.parametrize("what", ["undo", "redo", "refused"])
def test_the_walk_keeps_its_cost_after(what):
    def measure():
        before = _as_it_is_walk()
        document.open_bytes(DATA, name="grand.pdf")
        document.apply("rotate", lambda d: d[0].set_rotation(90), label="Rotation des pages")
        if what in ("undo", "redo"):
            document.undo()
        if what == "redo":
            document.redo()
        if what == "refused":
            with pytest.raises(document.OperationFailed):
                document.apply("refused", _refused)
        with document.locked() as doc:
            assert e43_pdfs.flag_of(doc) is False
        after = _walk_ms()
        return after <= before / 5, f"walk {after:.1f} ms after {what} against {before:.1f} ms as it is"

    e43_pdfs.holds_once_in_three(measure)

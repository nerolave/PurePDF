"""Step 40, points 1 to 7: the undo history weighs at most HISTORY_CAP bytes, the
HISTORY_KEPT most recent steps always kept.

The cap is lowered by monkeypatch of the module constant: no test keeps 512 MB in memory.
"""

from __future__ import annotations

import pymupdf
import pytest

from app.engine import document, pages
from app.engine.document import DocumentError
from tests.fixtures import e01_pdfs, e02_pdfs


def _state() -> list[tuple[int, str]]:
    """The exact document of the current state: rotation and text of each page."""
    with document.locked() as doc:
        return [(page.rotation, page.get_text().strip()) for page in doc]


def _depth() -> int:
    return len(document._s.undo)


def _snapshot_size() -> int:
    with document.locked() as doc:
        return len(document._snapshot(doc))


def _varied_operations():
    """Thirteen operations of every kind: rotation, deletion, insertion, move."""
    yield lambda: pages.rotate([0], 90)
    yield lambda: pages.delete([1])
    yield lambda: pages.insert([(e02_pdfs.source_pdf(), "s.pdf")], None, 0)
    yield lambda: pages.move([0], document.info()["page_count"])
    yield lambda: pages.rotate(None, 180)
    yield lambda: pages.delete([0, 2])
    yield lambda: pages.insert([(e02_pdfs.other_pdf(), "o.pdf")], None, 1)
    yield lambda: pages.move([2], 0)
    yield lambda: pages.rotate([1], 270)
    yield lambda: pages.move([0, 1], document.info()["page_count"])
    yield lambda: pages.delete([document.info()["page_count"] - 1])
    yield lambda: pages.insert([(e02_pdfs.words_pdf(["quartz"]), "q.pdf")], None, 0)
    yield lambda: pages.rotate([0, 1], 90)


def _run_varied() -> list[list[tuple[int, str]]]:
    """Run the operations; the states seen, the opening first."""
    states = [_state()]
    for op in _varied_operations():
        op()
        states.append(_state())
    assert len(states) == 14
    # every state differs from the one before: each step is visible
    assert all(a != b for a, b in zip(states, states[1:]))
    return states


def _undo_all_and_redo(states: list) -> None:
    """Undo step by step to the end, then redo to the final state, checking each state."""
    kept = _depth()
    for k in range(1, kept + 1):
        document.undo()
        assert _state() == states[-1 - k], k
    with pytest.raises(DocumentError) as err:
        document.undo()
    assert err.value.code == "nothing_to_undo"
    assert not document.info()["can_undo"]
    for k in range(kept - 1, -1, -1):
        document.redo()
        assert _state() == states[-1 - k], k
    with pytest.raises(DocumentError) as err:
        document.redo()
    assert err.value.code == "nothing_to_redo"


# ---- point 7: the constants -------------------------------------------------------------

def test_cap_and_kept_steps_are_module_constants_of_their_value():
    assert document.HISTORY_CAP == 512 * 1024 * 1024
    assert document.HISTORY_KEPT == 5


# ---- points 1 and 2: dropping the oldest steps ---------------------------------------------

def test_oldest_steps_are_dropped_while_the_history_weighs_more_than_the_cap(monkeypatch):
    document.open_bytes(e02_pdfs.words_pdf(), name="w.pdf")
    size = _snapshot_size()
    # rotations only: every snapshot weighs about the same; room for three of them
    monkeypatch.setattr(document, "HISTORY_CAP", int(size * 3.5))
    monkeypatch.setattr(document, "HISTORY_KEPT", 2)
    depths = []
    for i in range(10):
        pages.rotate([i % 5], 90)
        depths.append(_depth())
    assert depths == [1, 2, 3, 3, 3, 3, 3, 3, 3, 3]
    assert document.info()["undo_dropped"] == 7
    weight = sum(len(step[2]) for step in document._s.undo)
    assert weight <= document.HISTORY_CAP
    # the oldest went first: the steps left are the three last rotations
    assert [step[3] for step in document._s.undo] == [7, 8, 9]


def test_the_last_kept_steps_stay_even_when_they_alone_weigh_more_than_the_cap(monkeypatch):
    document.open_bytes(e02_pdfs.words_pdf(), name="w.pdf")
    monkeypatch.setattr(document, "HISTORY_CAP", 0)
    for i in range(8):
        pages.rotate([i % 5], 90)
        assert _depth() == min(i + 1, 5)
    assert document.info()["undo_dropped"] == 3
    assert document.info()["can_undo"]


def test_nothing_is_dropped_under_the_cap():
    document.open_bytes(e02_pdfs.words_pdf(), name="w.pdf")
    for i in range(12):
        pages.rotate([i % 5], 90)
    assert _depth() == 12
    assert document.info()["undo_dropped"] == 0


# ---- point 3: undo, redo and a refused operation drop nothing ------------------------------

def test_undo_redo_and_a_refused_operation_drop_nothing(monkeypatch):
    document.open_bytes(e02_pdfs.words_pdf(), name="w.pdf")
    for i in range(8):
        pages.rotate([i % 5], 90)
    assert _depth() == 8
    monkeypatch.setattr(document, "HISTORY_CAP", 0)  # read at each operation
    document.undo()
    assert (_depth(), len(document._s.redo)) == (7, 1)
    document.redo()
    assert (_depth(), len(document._s.redo)) == (8, 0)

    def broken(doc):
        doc.new_page()
        raise RuntimeError("refused")

    with pytest.raises(DocumentError) as err:
        document.apply("broken", broken)
    assert err.value.code == "operation_failed"
    assert _depth() == 8 and document.info()["undo_dropped"] == 0
    # the next operation done drops the oldest down to the kept steps
    pages.rotate([0], 90)
    assert _depth() == 5 and document.info()["undo_dropped"] == 4


# ---- point 4: the kept steps stay right ----------------------------------------------------

def test_kept_steps_give_back_each_exact_document_after_drops(monkeypatch):
    document.open_bytes(e02_pdfs.words_pdf(), name="w.pdf")
    monkeypatch.setattr(document, "HISTORY_CAP", 0)
    states = _run_varied()
    assert _depth() == 5 and document.info()["undo_dropped"] == 8
    _undo_all_and_redo(states)


def test_kept_steps_stay_right_with_a_middle_cap(monkeypatch):
    document.open_bytes(e02_pdfs.words_pdf(), name="w.pdf")
    _run_varied()
    sizes = [len(step[2]) for step in document._s.undo]  # a first pass, nothing dropped
    assert len(sizes) == 13
    document.open_bytes(e02_pdfs.words_pdf(), name="w.pdf", discard=True)
    # room for the eight last steps, not for a ninth: five dropped, eight kept. Half a step more, since
    # the size of a step changes by a few bytes from one run to the next (its compressed identifiers)
    monkeypatch.setattr(document, "HISTORY_CAP", sum(sizes[-8:]) + min(sizes) // 2)
    states = _run_varied()
    assert document.info()["undo_dropped"] == 5 and _depth() == 8
    _undo_all_and_redo(states)


def test_password_pdf_keeps_its_protection_after_drops_undos_and_a_save(monkeypatch, tmp_path):
    data = e01_pdfs.encrypted_pdf()
    document.open_bytes(data, name="p.pdf", password=e01_pdfs.PASSWORD)
    monkeypatch.setattr(document, "HISTORY_CAP", 0)
    states = [_state()]
    ops = [lambda: pages.insert([(e02_pdfs.words_pdf(), "w.pdf")], None, 0)]
    ops += [lambda i=i: pages.rotate([i % 6], 90) for i in range(4)]
    ops += [lambda: pages.move([0], 6), lambda: pages.delete([1]), lambda: pages.rotate(None, 90)]
    for op in ops:
        op()
        states.append(_state())
    assert document.info()["undo_dropped"] == 3 and document.info()["encrypted"]
    _undo_all_and_redo(states)
    target = tmp_path / "saved.pdf"
    document.save(str(target))
    original = pymupdf.open(stream=data, filetype="pdf")
    written = pymupdf.open(str(target))
    try:
        assert written.needs_pass
        assert not written.authenticate("wrong")
        assert written.authenticate(e01_pdfs.PASSWORD)
        assert original.authenticate(e01_pdfs.PASSWORD)
        assert written.metadata["encryption"] == original.metadata["encryption"]
        assert written.permissions == original.permissions
        assert [(p.rotation, p.get_text().strip()) for p in written] == states[-1]
    finally:
        written.close()
        original.close()
    # the undo snapshots of the protected file still read after the save
    document.undo()
    assert _state() == states[-2]


# ---- point 5: the modified state -----------------------------------------------------------

def test_saved_state_dropped_leaves_the_document_modified_to_the_end(monkeypatch, tmp_path):
    document.open_bytes(e02_pdfs.words_pdf(), name="w.pdf")
    monkeypatch.setattr(document, "HISTORY_CAP", 0)
    pages.rotate([0], 90)
    document.save(str(tmp_path / "one.pdf"))
    assert not document.is_modified()
    for i in range(6):
        pages.rotate([i % 5], 90)
    assert document.info()["undo_dropped"] == 2  # the saved state is among them
    while document.info()["can_undo"]:
        assert document.undo()["modified"]
    assert document.is_modified()


def test_saved_state_kept_says_not_modified_when_back_to_it(monkeypatch, tmp_path):
    document.open_bytes(e02_pdfs.words_pdf(), name="w.pdf")
    monkeypatch.setattr(document, "HISTORY_CAP", 0)
    for i in range(3):
        pages.rotate([i], 90)
    document.save(str(tmp_path / "three.pdf"))
    for i in range(4):
        pages.rotate([i], 180)
    assert document.info()["undo_dropped"] == 2  # the saved state (third) is kept
    seen = [document.undo()["modified"] for _ in range(5)]
    assert seen == [True, True, True, False, True]
    assert not document.info()["can_undo"]
    assert not document.redo()["modified"]


# ---- point 6: the counter of info() --------------------------------------------------------

def test_dropped_counter_is_zero_counts_and_is_reset_by_another_opening(monkeypatch):
    document.open_bytes(e02_pdfs.words_pdf(), name="w.pdf")
    assert document.info()["undo_dropped"] == 0
    monkeypatch.setattr(document, "HISTORY_CAP", 0)
    for i in range(7):
        pages.rotate([i % 5], 90)
        assert document.info()["undo_dropped"] == max(0, i + 1 - 5)
    info = document.info()
    assert info["can_undo"] and info["undo_label"] == "Rotation des pages" and not info["can_redo"]
    for _ in range(5):
        document.undo()
    info = document.info()
    assert info["undo_dropped"] == 2  # an undo leaves the counter as it is
    assert not info["can_undo"] and info["undo_label"] is None
    assert info["can_redo"] and info["redo_label"] == "Rotation des pages"
    document.open_bytes(e01_pdfs.simple_pdf(), name="other.pdf", discard=True)
    assert document.info()["undo_dropped"] == 0
    document.close()
    assert document.info() == {"open": False}

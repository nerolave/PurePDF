"""Step 65, point 2 (40 B02): the undo history stays bounded during a series of undos.

Before the fix, ``document._trim`` ran only at the end of ``apply``: each undo moved the current
state, heavier when the operations had grown the document, onto the « Rétablir » stack, and the
history went past HISTORY_CAP until the next operation. Expected: an undo or a redo never drops a
step of the « Annuler » stack (step 40, point 3), but the farthest steps of the « Rétablir » stack
are dropped while the history weighs more than the cap, the HISTORY_KEPT nearest always kept; the
steps kept still give back each exact document.
"""

from __future__ import annotations

import pytest

from app.engine import document, pages
from app.engine.document import DocumentError
from tests.fixtures import e02_pdfs


def _weight() -> int:
    return sum(len(step[2]) for step in document._s.undo) + sum(len(step[2]) for step in document._s.redo)


def _pages() -> int:
    return document.info()["page_count"]


@pytest.mark.xfail(strict=True, raises=AssertionError, reason="B02 carried: dropping redo steps breaks point 4 of step 40 (test_kept_steps_stay_right_with_a_middle_cap); a choice for the human")
def test_a_series_of_undos_keeps_the_history_under_the_cap(monkeypatch):
    document.open_bytes(e02_pdfs.words_pdf(), name="w.pdf")
    for _ in range(10):  # each insertion makes the document heavier
        pages.insert([(e02_pdfs.source_pdf(), "s.pdf")], None, 0)
    assert document._s.redo == [] and len(document._s.undo) == 10
    cap = _weight()  # the history just fits the cap after the last operation
    monkeypatch.setattr(document, "HISTORY_CAP", cap)
    monkeypatch.setattr(document, "HISTORY_KEPT", 2)
    final = _pages()
    for k in range(1, 11):
        document.undo()
        # point 3 of step 40: an undo drops no step of « Annuler »
        assert len(document._s.undo) == 10 - k
        weight, kept = _weight(), len(document._s.redo)
        assert weight <= cap or kept <= document.HISTORY_KEPT, (k, weight, cap, kept)
    with pytest.raises(DocumentError):
        document.undo()
    assert document.info()["undo_dropped"] == 0
    # the nearest redo steps stay and give back their documents, then the redo stops
    redone = []
    while document.info()["can_redo"]:
        document.redo()
        redone.append(_pages())
        assert _weight() <= cap or len(document._s.redo) <= document.HISTORY_KEPT
    assert redone and redone == sorted(redone) and redone[-1] <= final
    assert len(redone) >= document.HISTORY_KEPT

"""Fix of 2026-11-29 (review of the engine, finding 10): a failed or late child of the tables was
remembered as « no table on this page ».

``selection.tables`` turned any exception of ``_apart("tables", ...)`` (the timeout of a busy PC,
a broken pool) into an empty list, then stored it in ``_tables_cache`` for the revision: until
the next change of the document the page had no table to copy.

Expected: only an answer of the child is kept; a failure answers no table, says ``failed``, and
the next call asks the child again.

No child process here: ``_apart`` is replaced.
"""

from __future__ import annotations

import pymupdf
import pytest

from app.engine import document, selection

FOUND = [{"bbox": (50.0, 50.0, 250.0, 90.0), "rows": [[{"text": "a"}, {"text": "b"}]],
          "cells": [[(50.0, 50.0, 150.0, 90.0), (150.0, 50.0, 250.0, 90.0)]]}]


def _open() -> None:
    doc = pymupdf.open()
    doc.new_page().insert_text((72, 100), "Texte de la page", fontsize=12)
    document.open_bytes(doc.tobytes(), name="tableau.pdf")


@pytest.fixture
def child(monkeypatch):
    """The child of the tables replaced: it fails as long as ``state["fail"]`` holds an exception."""
    state = {"fail": None, "calls": 0}

    def apart(kind, _fn, *_args):
        assert kind == "tables"
        state["calls"] += 1
        if state["fail"] is not None:
            raise state["fail"]
        return [dict(t) for t in FOUND]

    monkeypatch.setattr(selection, "_apart", apart)
    return state


@pytest.mark.parametrize("failure", [TimeoutError("late"), RuntimeError("broken pool")],
                         ids=["late", "broken"])
def test_a_failed_child_is_not_remembered_as_no_table(child, failure):
    _open()
    child["fail"] = failure
    first = selection.tables(0)
    assert first["tables"] == []

    child["fail"] = None
    second = selection.tables(0)
    assert child["calls"] == 2  # asked again: the failure was not kept
    assert [t["index"] for t in second["tables"]] == [1]
    assert second["tables"][0]["rows"] == FOUND[0]["rows"]
    assert first.get("failed") is True and "failed" not in second


def test_an_answer_of_the_child_is_still_remembered(child):
    _open()
    first = selection.tables(0)
    assert len(first["tables"]) == 1 and "failed" not in first
    assert selection.tables(0) == first
    assert child["calls"] == 1


def test_a_page_without_table_is_still_remembered(child, monkeypatch):
    monkeypatch.setitem(globals(), "FOUND", [])
    _open()
    assert selection.tables(0)["tables"] == []
    assert selection.tables(0)["tables"] == []
    assert child["calls"] == 1

"""B01 (review of round 1, step 31): preconditions of the step 31 tests raise AssertionError.

A failed setup (a file that never appears, a child that gives no address, a conversion that
ended too soon) then reads as a defect of the behaviour under test, and a non strict xfail with
``raises=AssertionError`` cannot tell them apart. Expected: a precondition that does not hold
raises an exception of its own. The helper ``_wait_file`` of ``tests/test_e31_moteur.py`` stands
for the five places named in the defect (moteur 155, 220, 369; bandeau 132; word 73).
"""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent


def _moteur():
    spec = importlib.util.spec_from_file_location("e31_moteur_b01", HERE / "test_e31_moteur.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_a_file_that_never_appears_is_no_assertion_error(tmp_path):
    wait_file = _moteur()._wait_file
    try:
        wait_file(tmp_path / "never", timeout=0.2)
    except Exception as exc:  # noqa: BLE001 - the kind of the exception is what is judged
        raised = exc
    else:
        raise RuntimeError("_wait_file returned for a file that does not exist")
    assert not isinstance(raised, AssertionError), f"precondition raised {raised!r}"

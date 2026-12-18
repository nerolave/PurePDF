"""Step 34 (with step 33): the children of the reading and of the tables run at the idle priority.

Each tab of step 34 has its own engine, and each engine starts its own child for the tables of the
selection (step 33) while the next tabs open. The child lowered its priority by
SetPriorityClass(GetCurrentProcess(), IDLE) called without the types of ctypes: on a 64-bit Python
the pseudo handle was cut to 32 bits, the call failed (error 6, invalid handle) without a word, and
the child stayed at the normal priority, beside the page images of every tab.
Expected: the child of each kind is at IDLE_PRIORITY_CLASS (0x40) once started.
"""

from __future__ import annotations

import os

import psutil
import pytest

from app.engine import selection

pytestmark = pytest.mark.skipif(os.name != "nt", reason="priority classes of Windows")


class Precondition(Exception):
    pass


def _class_of_the_child() -> tuple[int, int]:
    p = psutil.Process()
    return p.pid, p.nice()


@pytest.mark.parametrize("kind", ["tables", "read"])
def test_the_child_of_the_reading_runs_at_the_idle_priority(kind):
    try:
        pid, priority = selection._apart(kind, _class_of_the_child)
        if pid == os.getpid():
            raise Precondition("the call ran in the server itself, not in a child")
        assert priority == psutil.IDLE_PRIORITY_CLASS, (
            f"the child {kind} stays at the priority class {priority}, not idle ({psutil.IDLE_PRIORITY_CLASS})")
    finally:
        pool = selection._pools.pop(kind, None)
        if pool is not None:
            pool.shutdown(wait=True)

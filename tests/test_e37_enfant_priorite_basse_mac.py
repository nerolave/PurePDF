"""Step 37 (with step 34): on a Mac, the child of the reading and of the tables lowers its priority.

On Windows the child takes IDLE_PRIORITY_CLASS (test_e34_enfant_de_lecture_en_priorite_basse).
macOS has no priority class: the child calls ``os.nice(10)`` itself, at its start, so that the page
images of every tab come first. A refusal of the system (OSError) leaves the child at its priority
and must not stop it.

macOS is simulated (``os.name`` and ``sys.platform``); ``os.nice`` is replaced by a recorder, and
the thread that watches the parent by a recorder too, so that no loop outlives the test.
"""

from __future__ import annotations

import os
import sys
import threading
import types

from app.engine import selection


def _run_child_start(monkeypatch, nice) -> list[str]:
    started: list[str] = []

    class Thread:
        def __init__(self, target=None, name=None, daemon=None):
            self.name = name

        def start(self):
            started.append(self.name)

    monkeypatch.setattr(selection, "threading", types.SimpleNamespace(Thread=Thread, Event=threading.Event))
    monkeypatch.setattr(os, "nice", nice, raising=False)
    with monkeypatch.context() as mac:
        mac.setattr(sys, "platform", "darwin")
        mac.setattr(os, "name", "posix")
        selection._child_start()
    return started


def test_the_child_lowers_its_priority_by_nice_10_on_a_mac(monkeypatch):
    calls: list[int] = []

    def nice(increment):
        calls.append(increment)
        return increment

    started = _run_child_start(monkeypatch, nice)
    assert calls == [10], f"os.nice called with {calls}, expected [10]"
    assert started == ["parent-watch"], "the watch of the parent must still start"


def test_a_refused_nice_does_not_stop_the_child(monkeypatch):
    def nice(increment):
        raise PermissionError("refused by the system")

    started = _run_child_start(monkeypatch, nice)
    assert started == ["parent-watch"], "after a refused nice, the watch of the parent must still start"


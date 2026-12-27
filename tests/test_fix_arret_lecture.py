"""Fix arret-lecture (2026-12-27): a reading stopped while its page leaves for the child gives everything back.

Python 3.12 never frees the thread that sends a page (nor the page) when the child is ended before that
thread began to write: the process then waits for it for ever at its own end."""

from __future__ import annotations

import threading
import time
from concurrent.futures import ProcessPoolExecutor

import pytest

from app.engine import selection
from app.engine.document import DocumentError

PAGE = 60_000_000  # bytes: the picture of a large page, long enough to prepare


def _sleep(_data):
    time.sleep(60)


def _stop():
    raise DocumentError("ocr_cancelled", "the reading was stopped", status=409)


def _left(before: set) -> list[str]:
    """The threads started since ``before`` and still there once they had the time to end."""
    end = time.monotonic() + 15
    while time.monotonic() < end:
        left = [t.name for t in threading.enumerate() if t not in before]
        if not left:
            return []
        time.sleep(0.1)
    return left


def test_a_stop_asked_before_the_call_gives_nothing_to_the_child(monkeypatch):
    given = []
    monkeypatch.setattr(ProcessPoolExecutor, "submit", lambda *a, **k: given.append(a))
    with selection.stepping(_stop), pytest.raises(DocumentError) as err:
        selection._apart("stopped", _sleep, b"")
    assert err.value.code == "ocr_cancelled" and given == [] and not selection._busy.get("stopped")


def test_a_stop_asked_as_the_page_leaves_keeps_no_thread(monkeypatch):
    given = []
    submit = ProcessPoolExecutor.submit
    monkeypatch.setattr(ProcessPoolExecutor, "submit",
                        lambda *a, **k: (given.append(time.monotonic()), submit(*a, **k))[1])

    def step():
        if given:
            _stop()

    before = set(threading.enumerate())
    with selection.stepping(step), pytest.raises(DocumentError) as err:
        selection._apart("stopped", _sleep, b"x" * PAGE)
    assert err.value.code == "ocr_cancelled" and len(given) == 1
    assert "stopped" not in selection._pools
    assert _left(before) == []

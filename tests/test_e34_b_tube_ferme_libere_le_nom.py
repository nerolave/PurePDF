"""Step 34, fix « tube nommé »: closing the pipe of the window frees its name.

``PipeListener.accept`` of multiprocessing creates a new instance of the named pipe first and
queues it afterwards; ``Listener.close`` closes only the instances queued at that moment. When
``_Instance.close`` closed the listener while the thread of ``_serve`` stood between the two, the
new instance was closed by nobody: the name stayed taken until the end of the process, and the
next launch of the editor could not claim it (seen once under load on 2026-11-27, in
``test_the_pipe_takes_a_path_and_only_one_window_holds_it``).

The crossing is made deterministic here, without the real window: the creation of the new
instance is held on an event, and released only once ``close`` either closed the listener (the
defect) or is seen waiting for the thread (the fix).
"""

from __future__ import annotations

import os
import threading
import time

import pytest

import app.window as appwin

pytestmark = pytest.mark.skipif(os.name != "nt", reason="the window of the editor is a Windows one")


@pytest.fixture
def address(monkeypatch, tmp_path):
    monkeypatch.setenv("EDITOR_CDP_USER_DATA", str(tmp_path / "wv2"))
    return appwin.instance_address()


def _hold_the_next_accept(instance):
    """Hold the thread of the pipe inside its next ``accept``, after the new instance of the pipe
    exists and before it is queued. Returns (entered, release)."""
    pipe = instance._listener._listener  # the PipeListener of multiprocessing
    real, entered, release = pipe._new_handle, threading.Event(), threading.Event()

    def late(first=False):
        handle = real(first)  # the new instance exists...
        entered.set()
        release.wait(60)  # ...and the thread is late to queue it
        return handle

    pipe._new_handle = late
    return entered, release


def test_closing_while_the_pipe_thread_accepts_again_frees_the_name(address, monkeypatch):
    # the wait of close() for the thread is long here: the test releases the thread itself
    monkeypatch.setattr(appwin._Instance, "_CLOSE_WAIT", 30.0, raising=False)
    first = appwin._Instance(address)
    if not first.claim():
        raise RuntimeError("precondition: the pipe of this test is free")
    entered, release = _hold_the_next_accept(first)
    woken, closed = threading.Event(), threading.Event()
    try:
        first.deliver_to(lambda _path: None)
        if not appwin.hand_over(address, None):
            raise RuntimeError("precondition: the window in place takes a launch")
        if not entered.wait(10):
            raise RuntimeError("precondition: the pipe thread accepts again")

        real_hand_over, real_close = appwin.hand_over, first._listener.close

        def hand_over(*args, **kwargs):
            try:
                return real_hand_over(*args, **kwargs)
            finally:
                woken.set()

        def close_listener():
            try:
                real_close()
            finally:
                closed.set()

        monkeypatch.setattr(appwin, "hand_over", hand_over)
        first._listener.close = close_listener

        closer = threading.Thread(target=first.close, daemon=True)
        closer.start()
        if not woken.wait(10):
            raise RuntimeError("precondition: close() wakes the pipe thread")
        # the defect closes the listener right after the wake, the thread still held; the fix
        # waits for the thread, so the listener stays open until the release below
        closed_before_the_thread_ended = closed.wait(1.0)
    finally:
        release.set()
    closer.join(20)
    assert not closer.is_alive(), "close() did not return once the pipe thread ended"
    assert closed.is_set()

    again = appwin._Instance(address)
    try:
        assert again.claim(), (
            "an instance of the pipe outlived close(): the name stays taken "
            f"(listener closed before the thread ended: {closed_before_the_thread_ended})")
    finally:
        again.close()


def test_closing_never_waits_for_a_stuck_pipe_thread_beyond_its_bound(address, monkeypatch):
    """A guard of the fix, not a proof of the defect: the close of the window returns within
    its bound when the thread of the pipe never ends."""
    monkeypatch.setattr(appwin._Instance, "_CLOSE_WAIT", 0.3, raising=False)
    first = appwin._Instance(address)
    if not first.claim():
        raise RuntimeError("precondition: the pipe of this test is free")
    entered, release = _hold_the_next_accept(first)
    try:
        first.deliver_to(lambda _path: None)
        if not appwin.hand_over(address, None):
            raise RuntimeError("precondition: the window in place takes a launch")
        if not entered.wait(10):
            raise RuntimeError("precondition: the pipe thread accepts again")
        closer = threading.Thread(target=first.close, daemon=True)
        started = time.monotonic()
        closer.start()
        closer.join(10)
        took = time.monotonic() - started
        assert not closer.is_alive(), "close() is stuck behind the thread of the pipe"
        assert took < 5, f"close() took {took:.1f} s with a bound of 0.3 s"
    finally:
        release.set()

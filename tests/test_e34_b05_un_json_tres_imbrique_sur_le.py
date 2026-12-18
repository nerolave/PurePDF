"""B05 of step 34: a JSON nested very deep on the named pipe raised a RecursionError in its thread.

Expected: the message is ignored without any trace (a message of a later launch is bytes of a JSON
object {"open": path}; anything else is dropped), and the pipe keeps serving.
"""

from __future__ import annotations

import contextlib
import os
import threading

import pytest

import app.window as appwin

pytestmark = pytest.mark.skipif(os.name != "nt", reason="the named pipe is a Windows one")


def test_a_deep_json_is_dropped_without_a_trace(monkeypatch, tmp_path):
    from multiprocessing.connection import Client

    monkeypatch.setenv("EDITOR_CDP_USER_DATA", str(tmp_path / "wv2"))
    address = appwin.instance_address()
    raised = []
    monkeypatch.setattr(threading, "excepthook", lambda args: raised.append(args.exc_type))
    got = []
    holder = appwin._Instance(address)
    if not holder.claim():
        raise RuntimeError("precondition: the pipe of this test is free")
    holder.deliver_to(got.append)
    try:
        conn = Client(address, family="AF_PIPE")
        conn.send_bytes(b"[" * 60000)
        with contextlib.suppress(OSError, EOFError):
            conn.poll(2)  # the pipe drops the message and closes this connection
        conn.close()
        assert appwin.hand_over(address, str(tmp_path / "ok.pdf"))
    finally:
        holder.close()
    assert raised == []
    assert got == [str(tmp_path / "ok.pdf")]

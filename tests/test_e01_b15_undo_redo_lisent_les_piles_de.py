"""B15: undo and redo read the undo history under the document lock.

An undo that waits for the lock while another request opens document B must act
on the history of B (empty here), never pop a snapshot of the previous document A
and load it under the name and path of B (a save would then write A into B).
"""

from __future__ import annotations

import threading

import pytest

from app.engine import document
from fixtures import e01_pdfs


class _SpyLock:
    """The engine lock, telling when a thread other than its owner waits for it."""

    def __init__(self, owner: threading.Thread):
        self.inner = threading.RLock()
        self.owner = owner
        self.waiting = threading.Event()

    def __enter__(self):
        if threading.current_thread() is not self.owner:
            self.waiting.set()
        self.inner.acquire()
        return self

    def __exit__(self, *exc):
        self.inner.release()
        return False


def _text() -> str:
    with document.locked() as doc:
        return "".join(page.get_text() for page in doc)


@pytest.mark.parametrize("step", ["undo", "redo"])
def test_step_waiting_for_the_lock_acts_on_the_document_opened_meanwhile(step, monkeypatch, tmp_path):
    a_path = tmp_path / "A.pdf"
    a_path.write_bytes(e01_pdfs.multi_page_pdf())
    b_path = tmp_path / "B.pdf"
    b_path.write_bytes(e01_pdfs.simple_pdf("DocumentB"))

    document.open_path(str(a_path))
    document.apply("stamp", lambda d: d[0].insert_text((72, 300), "STAMP_A", fontsize=12))
    if step == "redo":
        document.undo()
    assert document.info()[f"can_{step}"]

    spy = _SpyLock(threading.current_thread())
    monkeypatch.setattr(document, "_lock", spy)
    outcome = {}

    def worker():
        try:
            outcome["info"] = getattr(document, step)()
        except document.DocumentError as exc:
            outcome["error"] = exc.code

    with spy:
        thread = threading.Thread(target=worker, daemon=True)
        thread.start()
        assert spy.waiting.wait(10), f"{step}() never asked for the lock"
        document.open_path(str(b_path), discard=True)
        b_text = _text()
    thread.join(10)
    assert not thread.is_alive()

    assert outcome == {"error": f"nothing_to_{step}"}
    info = document.info()
    assert info["name"] == "B.pdf" and info["path"] == str(b_path)
    assert info["page_count"] == 1 and not info["modified"]
    assert not info["can_undo"] and not info["can_redo"]
    assert _text() == b_text and "DocumentB" in b_text and "STAMP_A" not in b_text

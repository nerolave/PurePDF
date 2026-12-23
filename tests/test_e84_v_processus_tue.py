"""Step 84, validation: the child process that reads is ended from outside while a page is read.

Ended once, it is started again and the reading goes to its end; ended twice for the same page, the
reading fails with its name, the document is as it was, and the next reading works.
"""

from __future__ import annotations

import threading
import time

import pytest

from app.engine import document, ocr, selection
from app.engine.document import DocumentError
from fixtures import e05_pdfs
from test_e84_moteur import dense_scan


def _end_child(seen: set) -> None:
    """End the child under way (one not in ``seen``), once it reads."""
    end = time.monotonic() + 30
    while time.monotonic() < end:
        pool = selection._pools.get("ocr")
        for child in list((pool._processes or {}).values()) if pool else []:
            if child.is_alive() and child.pid not in seen:
                seen.add(child.pid)
                time.sleep(1.0)  # started, the page submitted
                child.terminate()
                child.join(10)
                return
        time.sleep(0.05)
    raise AssertionError("precondition: no child was reading")


@pytest.mark.parametrize("times", [1, 2])
def test_the_reading_outlives_its_child_or_says_its_failure(times, monkeypatch):
    folder = e05_pdfs.tessdata_dir()
    if folder is None:
        pytest.skip("no tessdata")
    monkeypatch.setenv(ocr.ENV, str(folder))
    before = document.open_bytes(dense_scan(2), name="scan.pdf")
    out = {}

    def run():
        try:
            out["pages"] = ocr.recognise()["recognised"]
        except DocumentError as exc:
            out["error"] = (exc.code, exc.extra.get("label"))

    thread = threading.Thread(target=run)
    thread.start()
    seen = set()
    for _ in range(times):
        _end_child(seen)
    thread.join(90)
    assert len(seen) == times and not thread.is_alive()
    assert ocr.progress()["running"] is False
    if times == 1:
        assert out == {"pages": [0, 1]}
        return
    assert out == {"error": ("operation_failed", ocr.LABEL_OCR)}
    assert document.info() == before
    assert ocr.recognise()["recognised"] == [0, 1]

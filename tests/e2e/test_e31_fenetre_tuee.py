"""Step 31, point 2: the child of the server and the engine dies with its window, even killed.

Skipped unless EDITOR_TEST_REAL_WINDOW=1. The window process is killed as the task manager
kills it (no closing, no end of ``run``). The child holds the document lock first
(``/api/e31/hold``): the end of its standard input alone would leave it 10 s more
(``release_document``), so an end within 3 s is the job object of the window
(``JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE``).
"""

from __future__ import annotations

import os
import time

import psutil
import pytest

from test_e31_fermer_de_force import SEND, e31_window, engines, pdf_file

pytestmark = pytest.mark.skipif(os.environ.get("EDITOR_TEST_REAL_WINDOW") != "1",
                                reason="set EDITOR_TEST_REAL_WINDOW=1 to drive the real window")


def test_the_engine_dies_with_its_window_killed(browser, tmp_path):
    pdf = pdf_file(tmp_path / "tue.pdf")
    with e31_window(pdf, tmp_path, browser.browser_type) as (proc, page, state):
        children = engines(state["seen"].values())
        assert children, "the window has no child --serve --child"
        pids = {m.pid for m in children}
        top = next(m for m in children if m.ppid() not in pids)
        window_process = psutil.Process(top.ppid())
        assert "--child" not in window_process.cmdline()
        page.evaluate(SEND, ["/api/e31/hold", {"seconds": 120}])
        page.wait_for_timeout(500)
        state["killed"] = True
        window_process.kill()
        start = time.monotonic()
        _gone, alive = psutil.wait_procs(children, timeout=5)
        took = time.monotonic() - start
        assert alive == [], f"the child outlived its window: {[m.pid for m in alive]}"
        assert took < 3, f"the child ended {took:.1f} s after its window, not at once"

"""Step 34, defect: the same PDF opened twice from the Explorer while the window is open (two
launches close together, a double click done twice) gets two tabs (recette 34, point 2).

Each later launch hands its path to the window by the named pipe; the window asks the page
``Editor.tabs.openPath`` for each. ``openPath`` looks for a tab of that path in the paths the
tabs told already, but a new tab tells its path only once its document is open: the second
request, come while the first tab still loads, finds no tab of that path and opens a second
copy of the same PDF. Two tabs then edit and save the same file, each save overwriting the
other's.

Expected: one tab for this PDF, activated, whatever the moment of the second launch.
Skipped unless EDITOR_TEST_REAL_WINDOW=1.
"""

from __future__ import annotations

import os
import subprocess
import sys
import time

import pytest

from fixtures.e08_fenetre import COPY
from test_e31_fermer_de_force import e31_window
from test_e34_onglets import _pdf, _tabs

pytestmark = pytest.mark.skipif(os.environ.get("EDITOR_TEST_REAL_WINDOW") != "1",
                                reason="set EDITOR_TEST_REAL_WINDOW=1 to drive the real window")


class Precondition(Exception):
    pass


def _norm(path: str) -> str:
    return os.path.normcase(os.path.abspath(path)) if path else ""


def test_the_same_pdf_launched_twice_gets_one_tab(browser, tmp_path):
    a = _pdf(tmp_path / "ouvert.pdf", 2)
    b = _pdf(tmp_path / "double.pdf", 3)
    with e31_window(a, tmp_path, browser.browser_type) as (_proc, page, _state):
        page.wait_for_timeout(2500)  # the spare child of the next tab is ready
        env = dict(os.environ, EDITOR_CDP_USER_DATA=str(tmp_path / "wv2"), PYTHONPATH=str(COPY))
        env.pop("EDITOR_CDP_PORT", None)
        launches = [subprocess.Popen([sys.executable, "-P", "-m", "app", str(b)], cwd=tmp_path, env=env,
                                     creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                    for _ in range(2)]
        try:
            codes = [p.wait(timeout=60) for p in launches]
        finally:
            for p in launches:
                if p.poll() is None:
                    p.kill()
        if codes != [0, 0]:
            raise Precondition(f"the later launches did not hand their PDF over: {codes}")
        # the tabs settle: every one open, the same list for two seconds
        deadline = time.monotonic() + 30
        stable_since, last = time.monotonic(), None
        while True:
            now = _tabs(page)
            key = [(t["path"], t["open"]) for t in now]
            if key != last:
                last, stable_since = key, time.monotonic()
            if all(t["open"] for t in now) and len(now) >= 2 and time.monotonic() - stable_since > 2:
                break
            if time.monotonic() > deadline:
                raise Precondition(f"the tabs did not settle: {now}")
            page.wait_for_timeout(200)
        copies = [t for t in now if _norm(t["path"]) == _norm(str(b))]
        print("tabs", [(t["kind"], t["name"], t["port"]) for t in now])
        # leave nothing to ask at the closing: the documents are not modified
        assert len(copies) == 1, f"{len(copies)} tabs show {b.name}: {[(t['name'], t['port']) for t in now]}"

"""Step 52, defect of the validator (t1 ergonomics): « Reprendre » removes the copy of rescue at
once, and the document taken gets no copy of its own before the full delay (30 s by default).

A tab killed in that window (the same crash again, the task manager) leaves nothing: the
changes of the first session, made more than a minute before, are lost for good. Expected (point 1
of the recipe): a document modified and not saved has a copy of rescue at most one minute after its
last change; here the document taken is modified, its last change is more than a minute old, and
no copy exists. Point 3: nothing is thrown without the gesture « Jeter ».

Every server is a real ``python -P -m app --serve 0`` with the preferences of the test; the second
one runs with the delay of a real launch (no ``EDITEUR_PDF_SECOURS_DELAI``). Every process is killed
in a ``finally``.
"""

from __future__ import annotations

import contextlib
import os
import subprocess
import threading
import time
from pathlib import Path

import httpx
from playwright.sync_api import expect

from test_e52_copie_de_secours import ADDRESS, ROOT, _copies, _document, _open_and_change, _python, _wait_copy


class _Server:
    def __init__(self, run_dir: Path, prefs: Path, delay: str | None):
        assert "preferences" in str(prefs) and str(run_dir.parent.parent) in str(prefs), prefs  # basetemp of pytest
        run_dir.mkdir(parents=True, exist_ok=True)
        env = dict(os.environ, PYTHONPATH=str(ROOT), EDITEUR_PDF_PREFERENCES=str(prefs))
        for name in ("EDITOR_TEST_REAL_WINDOW", "EDITEUR_PDF_TEST_EXE", "EDITOR_TEST_ROUTES",
                     "EDITEUR_PDF_SECOURS_DELAI"):
            env.pop(name, None)
        if delay is not None:
            env["EDITEUR_PDF_SECOURS_DELAI"] = delay
        self.proc = subprocess.Popen([_python(), "-P", "-m", "app", "--serve", "0"], cwd=run_dir, env=env,
                                     stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        got = {}
        reader = threading.Thread(target=lambda: got.setdefault("line", self.proc.stdout.readline()),
                                  daemon=True)
        reader.start()
        reader.join(60)
        found = ADDRESS.match(got.get("line", b"").decode("ascii", "replace").strip())
        if not found:
            self.kill()
            raise AssertionError("the server gave no address")
        self.port, self.token = int(found.group(1)), found.group(2)
        self.url = f"http://127.0.0.1:{self.port}"
        self.page_url = f"{self.url}/#token={self.token}"
        self.http = httpx.Client(base_url=self.url, headers={"X-Editor-Token": self.token},
                                 timeout=60, trust_env=False)

    def kill(self) -> None:
        import psutil

        try:
            root = psutil.Process(self.proc.pid)
            members = [root, *root.children(recursive=True)]
        except psutil.NoSuchProcess:
            members = []
        for member in members:
            with contextlib.suppress(psutil.NoSuchProcess):
                member.kill()
        psutil.wait_procs(members, timeout=10)
        with contextlib.suppress(Exception):
            self.proc.wait(10)


def test_a_copy_taken_then_a_second_crash_loses_every_change(tmp_path, make_page, _preferences_file):
    started: list[_Server] = []
    try:
        original = _document(tmp_path)
        first = _Server(tmp_path / "run0", _preferences_file, "1")
        started.append(first)
        _open_and_change(first, original)
        changed_at = time.monotonic()
        (cid,) = _wait_copy(_preferences_file)
        first.kill()

        # the last change is now more than a minute old
        time.sleep(max(0.0, 62 - (time.monotonic() - changed_at)))

        second = _Server(tmp_path / "run1", _preferences_file, None)  # the delay of a real launch
        started.append(second)
        page = make_page(second)
        dialog = page.locator("#secours-dialog")
        dialog.get_by_role("button", name="Reprendre rapport.pdf").click()
        expect(page.locator("#doc-name")).to_have_text("rapport.pdf")
        expect(page.locator("#doc-modified")).to_be_visible()
        info = second.http.get("/api/document").json()
        assert info["modified"] and [p["rotation"] for p in info["pages"]] == [90, 90, 90]
        page.wait_for_timeout(3000)
        second.kill()  # the same crash again, a few seconds after « Reprendre »

        left = [n for names in _copies(_preferences_file).values() for n in names if n.endswith(".pdf")]
        third = _Server(tmp_path / "run2", _preferences_file, None)
        started.append(third)
        proposed = third.http.get("/api/secours").json()["copies"]
        assert left and proposed, (
            "the document taken was modified (its last change more than a minute old), yet after a "
            f"crash nothing is left in secours/ ({_copies(_preferences_file)}) and nothing is "
            f"proposed ({proposed}): the changes are lost")
    finally:
        for server in started:
            server.kill()

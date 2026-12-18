"""Step 48, security pass t4: the locks of mentions.json are those of one process, and each tab of
the window has its own child process (app/window.py, class _Tabs, step 34).

Defect: ``_MENTIONS_LOCK`` (app/routes/mentions.py) is a ``threading.Lock``: it orders the calls
of one child, never those of the child of another tab, which reads, changes and replaces the same
mentions.json of the same folder of the preferences. Two tabs that add a mention at the same time
lose one of the two (each read the file before the other wrote it), or one write is refused
(Windows refuses to replace a file another process holds open for reading): the category of
B05 and B14, between two tabs.

Expected (recette 6, and the rule of the fix of B05: no change of mentions.json is lost): every
mention added, by any tab, is in mentions.json at the end.

The second tab is a real second server process, ``python -m app --serve 0``, as the window starts
one per tab, with the same EDITEUR_PDF_PREFERENCES (a folder of the test).
"""

from __future__ import annotations

import os
import subprocess
import sys
import threading
from pathlib import Path

import httpx
import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def folder(tmp_path, monkeypatch):
    target = tmp_path / "prefs" / "preferences.json"
    monkeypatch.setenv("EDITEUR_PDF_PREFERENCES", str(target))
    return target.parent


@pytest.fixture
def second_tab(folder):
    """The child of a second tab: its own process, the same folder of the preferences."""
    env = {**os.environ, "EDITEUR_PDF_PREFERENCES": str(folder / "preferences.json"),
           "PYTHONPATH": os.pathsep.join(p for p in sys.path if p)}
    env.pop("EDITOR_TEST_REAL_WINDOW", None)
    env.pop("EDITEUR_PDF_TEST_EXE", None)
    proc = subprocess.Popen([sys.executable, "-m", "app", "--serve", "0"], cwd=ROOT, env=env,
                            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    killer = threading.Timer(60, proc.kill)
    killer.start()
    try:
        line = proc.stdout.readline().strip()
        killer.cancel()
        assert "/#token=" in line, f"the second server gave no address: {line!r}"
        url, token = line.split("/#token=")
        yield url, {"X-Editor-Token": token}
    finally:
        killer.cancel()
        proc.kill()
        proc.wait(10)


def test_two_tabs_adding_at_once_lose_no_mention(make_server, folder, second_tab):
    first = make_server()
    url_b, headers_b = second_tab
    tabs = [(first.url, first.headers()), (url_b, headers_b)]

    # precondition: both tabs work on the same mentions.json
    r = httpx.post(first.url + "/api/mentions", json={"text": "avant"}, headers=first.headers(), timeout=10)
    assert r.status_code == 200, r.text
    seen = httpx.get(url_b + "/api/mentions", headers=headers_b, timeout=10).json()
    assert [m["text"] for m in seen["mentions"]] == ["avant"]

    codes: list[tuple[int, str]] = []
    start = threading.Barrier(2)

    def tab(n: int) -> None:
        url, headers = tabs[n]
        start.wait()
        for i in range(12):
            r = httpx.post(url + "/api/mentions", json={"text": f"onglet{n}-{i}"}, headers=headers, timeout=30)
            codes.append((r.status_code, r.text[:120] if r.status_code != 200 else ""))

    threads = [threading.Thread(target=tab, args=(n,)) for n in (0, 1)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(120)

    refused = [c for c in codes if c[0] != 200]
    final = httpx.get(first.url + "/api/mentions", headers=first.headers(), timeout=10).json()
    texts = [m["text"] for m in final["mentions"]]
    lost = sorted({f"onglet{n}-{i}" for n in (0, 1) for i in range(12)} - set(texts))
    assert not refused and not lost, (
        f"{len(refused)} adds refused ({refused[:2]}), {len(lost)} adds lost of 24: {lost[:6]}")

"""Step 52, points 1 to 4: the copy of rescue, the frozen negative control of the recipe.

Each server is a real ``python -P -m app --serve 0`` process (the code of this copy, by
PYTHONPATH), with the folder of the preferences of the test (``EDITEUR_PDF_PREFERENCES``, never the
real one) and ``EDITEUR_PDF_SECOURS_DELAI=1``. A document is opened and changed by the API, the copy
is awaited in ``secours/``, the process is killed (its whole tree: the python.exe of a venv is a
launcher), then a new server and its page in Chromium: the proposal, « Reprendre », « Jeter ».
No real window, no executable, no clipboard. Every process is stopped, even on a failure.
"""

from __future__ import annotations

import contextlib
import json
import os
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

import httpx
import pytest
from playwright.sync_api import expect

from fixtures import e52_pdfs

ROOT = Path(__file__).resolve().parents[2]
ADDRESS = re.compile(r"^http://127\.0\.0\.1:(\d+)/#token=([A-Za-z0-9_-]+)$")


def _python() -> str:
    for folder in [ROOT, *ROOT.parents]:
        candidate = folder / ".venv" / "Scripts" / "python.exe"
        if candidate.is_file():
            return str(candidate)
    return sys.executable


class Served:
    """``python -P -m app --serve 0`` (``--child`` when asked), the preferences of the test."""

    def __init__(self, run_dir: Path, prefs: Path, child: bool = False):
        assert "preferences" in str(prefs) and str(run_dir.parent.parent) in str(prefs), prefs  # basetemp of pytest
        run_dir.mkdir(parents=True, exist_ok=True)
        env = dict(os.environ, PYTHONPATH=str(ROOT), EDITEUR_PDF_PREFERENCES=str(prefs),
                   EDITEUR_PDF_SECOURS_DELAI="1")
        for name in ("EDITOR_TEST_REAL_WINDOW", "EDITEUR_PDF_TEST_EXE", "EDITOR_TEST_ROUTES"):
            env.pop(name, None)
        args = [_python(), "-P", "-m", "app", "--serve", "0"] + (["--child"] if child else [])
        self.proc = subprocess.Popen(args, cwd=run_dir, env=env, stdin=subprocess.PIPE,
                                     stdout=subprocess.PIPE,
                                     creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        got = {}
        reader = threading.Thread(target=lambda: got.setdefault("line", self.proc.stdout.readline()),
                                  daemon=True)
        reader.start()
        reader.join(60)
        line = got.get("line", b"").decode("ascii", "replace").strip()
        found = ADDRESS.match(line)
        if not found:
            self.kill()
            raise AssertionError(f"the server gave no address: {line!r}")
        self.port, self.token = int(found.group(1)), found.group(2)
        self.url = f"http://127.0.0.1:{self.port}"
        self.page_url = f"{self.url}/#token={self.token}"
        self.http = httpx.Client(base_url=self.url, headers={"X-Editor-Token": self.token},
                                 timeout=60, trust_env=False)

    def kill(self) -> None:
        """The whole tree killed at once: no close, no hook, as the task manager does."""
        import psutil

        try:
            root = psutil.Process(self.proc.pid)
            members = [root, *root.children(recursive=True)]
        except psutil.NoSuchProcess:
            members = []
        for member in members:
            with contextlib.suppress(psutil.NoSuchProcess):
                member.kill()
        _gone, alive = psutil.wait_procs(members, timeout=10)
        assert not alive, [m.pid for m in alive]
        with contextlib.suppress(Exception):
            self.proc.wait(10)


@pytest.fixture
def served(tmp_path, _preferences_file):
    started = []

    def factory(child: bool = False) -> Served:
        s = Served(tmp_path / f"run{len(started)}", _preferences_file, child=child)
        started.append(s)
        return s

    yield factory
    for s in started:
        with contextlib.suppress(OSError):
            s.proc.stdin.close()
        s.kill()


def _rescue(prefs: Path) -> Path:
    return prefs.parent / "secours"


def _copies(prefs: Path) -> dict[str, list[str]]:
    """The files of the folder secours by id of copy."""
    out: dict[str, list[str]] = {}
    where = _rescue(prefs)
    for name in sorted(os.listdir(where)) if where.is_dir() else []:
        out.setdefault(name.lstrip(".")[:16], []).append(name)
    return out


def _wait(predicate, timeout: float = 20.0, what: str = "condition") -> None:
    deadline = time.monotonic() + timeout
    while not predicate():
        assert time.monotonic() < deadline, f"{what} never became true"
        time.sleep(0.1)


def _wait_copy(prefs: Path, count: int = 1) -> list[str]:
    def ready():
        return len([c for c, names in _copies(prefs).items() if f"{c}.json" in names]) >= count
    _wait(ready, what=f"{count} copies of rescue in secours/")
    return [c for c, names in _copies(prefs).items() if f"{c}.json" in names]


def _open_and_change(server: Served, path: Path, password: str | None = None) -> dict:
    r = server.http.post("/api/document/open-path", json={"path": str(path), "password": password})
    assert r.status_code == 200, r.text
    r = server.http.post("/api/pages/rotate", json={"all": True, "delta": 90})
    assert r.status_code == 200, r.text
    info = r.json()
    assert info["modified"] and info["can_undo"]
    return info


def _document(tmp_path: Path, name: str = "rapport.pdf", data: bytes | None = None) -> Path:
    folder = tmp_path / "docs"
    folder.mkdir(exist_ok=True)
    path = folder / name
    path.write_bytes(data if data is not None else e52_pdfs.healthy())
    return path


def _accept_dialogs(page) -> None:
    page.on("dialog", lambda dialog: dialog.accept())


# ---- point 1 then point 3: killed, proposed, taken -------------------------------------------

def test_point1_and_point3_a_killed_tab_leaves_a_copy_that_is_proposed_and_taken(
        tmp_path, served, make_page, _preferences_file):
    original = _document(tmp_path)
    before = original.read_bytes()
    first = served()
    changed = _open_and_change(first, original)
    (cid,) = _wait_copy(_preferences_file)
    # point 1: the copy changes neither « modifié », nor the history, nor the file of origin
    assert first.http.get("/api/document").json() == changed
    assert original.read_bytes() == before
    meta = json.loads((_rescue(_preferences_file) / f"{cid}.json").read_text(encoding="utf-8"))
    assert meta["name"] == "rapport.pdf" and meta["path"] == str(original)
    first.kill()
    assert f"{cid}.pdf" in _copies(_preferences_file)[cid]

    second = served()
    page = make_page(second)
    dialog = page.locator("#secours-dialog")
    expect(dialog).to_be_visible()
    expect(dialog).to_contain_text("rapport.pdf")
    expect(dialog).to_contain_text(re.compile(r"le \d\d/\d\d/\d{4} à \d\d:\d\d"))
    # nothing taken without the gesture
    assert second.http.get("/api/document").json() == {"open": False}
    assert f"{cid}.pdf" in _copies(_preferences_file)[cid]
    dialog.get_by_role("button", name="Reprendre rapport.pdf").click()
    expect(page.locator("#doc-name")).to_have_text("rapport.pdf")
    expect(page.locator("#doc-modified")).to_be_visible()
    expect(dialog).to_be_hidden()
    info = second.http.get("/api/document").json()
    assert info["open"] and info["modified"] and info["path"] == str(original)
    assert [p["rotation"] for p in info["pages"]] == [90, 90, 90], "the change was not in the copy"
    assert original.read_bytes() == before, "« Reprendre » touched the original"
    assert cid not in _copies(_preferences_file), "the copy taken stayed"


def test_point3_close_keeps_the_copies_and_throw_removes_one(tmp_path, served, make_page, _preferences_file):
    original = _document(tmp_path)
    before = original.read_bytes()
    first = served()
    _open_and_change(first, original)
    (cid,) = _wait_copy(_preferences_file)
    first.kill()

    second = served()
    page = make_page(second)
    dialog = page.locator("#secours-dialog")
    expect(dialog).to_be_visible()
    dialog.get_by_role("button", name="Fermer", exact=True).click()
    expect(dialog).to_be_hidden()
    assert f"{cid}.pdf" in _copies(_preferences_file)[cid], "« Fermer » threw the copy"
    page.reload()
    page.wait_for_function("window.Editor && Editor.ready")
    page.evaluate("Editor.ready")
    expect(dialog).to_be_visible()
    _accept_dialogs(page)
    dialog.get_by_role("button", name="Jeter rapport.pdf").click()
    expect(dialog).to_be_hidden()
    _wait(lambda: cid not in _copies(_preferences_file), what="the copy thrown")
    assert second.http.get("/api/document").json() == {"open": False}
    assert original.read_bytes() == before


# ---- point 2: save, close and the normal end remove the copy ----------------------------------

def test_point2_save_close_and_the_end_of_the_tab_leave_secours_empty(tmp_path, served, _preferences_file):
    original = _document(tmp_path)
    tab = served(child=True)
    _open_and_change(tab, original)
    _wait_copy(_preferences_file)
    assert tab.http.post("/api/document/save", json={}).status_code == 200
    _wait(lambda: _copies(_preferences_file) == {}, what="secours empty after « Enregistrer »")

    tab.http.post("/api/pages/rotate", json={"all": True, "delta": 90})
    _wait_copy(_preferences_file)
    r = tab.http.post("/api/document/close", json={"discard": True})
    assert r.status_code == 200, r.text
    _wait(lambda: _copies(_preferences_file) == {}, what="secours empty after « Fermer »")

    _open_and_change(tab, original)
    _wait_copy(_preferences_file)
    tab.proc.stdin.close()   # the end of the window, as app/window.py ends its child
    tab.proc.wait(30)
    _wait(lambda: _copies(_preferences_file) == {}, what="secours empty after the normal end")


# ---- point 4: two tabs, a protected PDF, an unreadable copy ------------------------------------

def test_point4_two_tabs_never_take_each_other_copy(tmp_path, served, _preferences_file):
    one, two = served(), served()
    _open_and_change(one, _document(tmp_path, "un.pdf"))
    _open_and_change(two, _document(tmp_path, "deux.pdf"))
    ids = _wait_copy(_preferences_file, 2)
    assert len(ids) == 2
    assert one.http.get("/api/secours").json() == {"copies": []}
    assert two.http.get("/api/secours").json() == {"copies": []}
    owner = {json.loads((_rescue(_preferences_file) / f"{c}.json").read_text(encoding="utf-8"))["name"]: c
             for c in ids}
    for verb in ("take", "throw"):
        r = two.http.post(f"/api/secours/{verb}", json={"id": owner["un.pdf"]})
        assert r.status_code == 409 and r.json()["error"] == "secours_taken", r.text
    assert len(_copies(_preferences_file)) == 2
    one.kill()
    listed = two.http.get("/api/secours").json()["copies"]
    assert [c["id"] for c in listed] == [owner["un.pdf"]] and listed[0]["name"] == "un.pdf"
    assert two.http.get("/api/document").json()["name"] == "deux.pdf"


def test_point4_a_protected_pdf_is_taken_with_its_password_never_written(
        tmp_path, served, make_page, _preferences_file):
    original = _document(tmp_path, "secret.pdf", e52_pdfs.protected())
    first = served()
    _open_and_change(first, original, e52_pdfs.PASSWORD)
    (cid,) = _wait_copy(_preferences_file)
    first.kill()
    for names in _copies(_preferences_file).values():
        for name in names:
            data = (_rescue(_preferences_file) / name).read_bytes()
            assert e52_pdfs.PASSWORD.encode() not in data and e52_pdfs.PASSWORD.encode("utf-16-le") not in data

    second = served()
    page = make_page(second)
    dialog = page.locator("#secours-dialog")
    dialog.get_by_role("button", name="Reprendre secret.pdf").click()
    password = page.locator("#password-dialog")
    expect(password).to_be_visible()
    page.locator("#password-input").fill(e52_pdfs.PASSWORD)
    password.get_by_role("button", name="Ouvrir le document").click()
    expect(page.locator("#doc-name")).to_have_text("secret.pdf")
    info = second.http.get("/api/document").json()
    assert info["modified"] and info["encrypted"] and info["path"] == str(original)
    assert cid not in _copies(_preferences_file)


def test_point4_an_unreadable_copy_is_proposed_to_be_thrown_without_error(served, make_page, _preferences_file):
    where = _rescue(_preferences_file)
    where.mkdir(parents=True)
    cid = "0f0f0f0f0f0f0f0f"
    (where / f"{cid}.pdf").write_bytes(b"%PDF-1.7 broken")
    (where / f"{cid}.json").write_text(json.dumps({"name": "abime.pdf", "path": None,
                                                   "saved": "2026-11-29T10:12:00"}), encoding="utf-8")
    server = served()
    assert server.http.get("/api/secours").status_code == 200
    r = server.http.post("/api/secours/take", json={"id": cid})
    assert r.status_code == 422 and r.json()["error"] == "secours_unreadable"
    page = make_page(server)
    dialog = page.locator("#secours-dialog")
    expect(dialog).to_contain_text("Copie illisible (abime.pdf)")
    expect(dialog.get_by_role("button", name=re.compile("^Reprendre"))).to_have_count(0)
    _accept_dialogs(page)
    dialog.get_by_role("button", name="Jeter Copie illisible (abime.pdf)").click()
    _wait(lambda: _copies(_preferences_file) == {}, what="the unreadable copy thrown")

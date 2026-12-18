"""Step 52, engine and routes without the page (recette .claude/conv/editeur-pdf/recettes/52.md).

The copy of rescue (points 1 to 4), « Enregistrer une copie » (5), the name proposed (6), the
journal (7), the sweep of the temporaries (9) and the truncated PDF (10). The folder of the
preferences is the one of the autouse fixture of tests/conftest.py: never the real one.
"""

from __future__ import annotations

import contextlib
import json
import os
import subprocess
import sys
import threading
import time
from datetime import date
from pathlib import Path

import pymupdf
import pytest
from fastapi.testclient import TestClient

from app.engine import document, journal, secours, vierge
from app.engine.document import DocumentError
from app.routes.preferences import preferences_path
from app.server import create_app
from fixtures import e52_pdfs

ROOT = Path(__file__).resolve().parents[1]
TOKEN = "e52-token-5521-xyz"
PORT = 8752
TODAY = date(2026, 11, 29)


def _client() -> TestClient:
    return TestClient(create_app(token=TOKEN, port=PORT), base_url=f"http://127.0.0.1:{PORT}",
                      headers={"X-Editor-Token": TOKEN}, raise_server_exceptions=False)


def _venv_python() -> str:
    for folder in [ROOT, *ROOT.parents]:
        candidate = folder / ".venv" / "Scripts" / "python.exe"
        if candidate.is_file():
            return str(candidate)
    return sys.executable


def _pdf(tmp_path: Path, name: str, data: bytes) -> Path:
    path = tmp_path / name
    path.write_bytes(data)
    return path


def _stamp(text: str = "AJOUT") -> None:
    document.apply("stamp", lambda d: d[0].insert_text((72, 300), text, fontsize=12))


def _rescue() -> Path:
    return preferences_path().parent / "secours"


def _files() -> list[str]:
    where = _rescue()
    return sorted(os.listdir(where)) if where.is_dir() else []


def _wait(predicate, timeout: float = 15.0, what: str = "condition") -> None:
    deadline = time.monotonic() + timeout
    while not predicate():
        assert time.monotonic() < deadline, f"{what} never became true"
        time.sleep(0.05)


@pytest.fixture
def fast(monkeypatch):
    """The thread of the copies started, its delay at the lowest bound (1 s)."""
    monkeypatch.setattr(secours, "DELAY", 1.0)
    monkeypatch.delenv(secours.ENV_DELAY, raising=False)
    secours.start()
    yield
    document.close()
    secours.forget()


def _read(path: Path) -> bytes:
    """The bytes of ``path``; Windows refuses a reading while the thread replaces the file."""
    for _ in range(100):
        try:
            return path.read_bytes()
        except PermissionError:
            time.sleep(0.02)
    return path.read_bytes()


def _kill_tree(proc: subprocess.Popen) -> None:
    """Kill ``proc`` and its children: the python.exe of a venv is a launcher of the real one."""
    import psutil

    try:
        members = [psutil.Process(proc.pid), *psutil.Process(proc.pid).children(recursive=True)]
    except psutil.NoSuchProcess:
        members = []
    for member in members:
        with contextlib.suppress(psutil.NoSuchProcess):
            member.kill()
    _gone, alive = psutil.wait_procs(members, timeout=10)
    assert not alive, [m.pid for m in alive]
    proc.wait(10)


def _own_pdf() -> Path:
    return _rescue() / f"{secours.OWN}.pdf"


def _state() -> tuple:
    s = document._s
    return (s.state_id, s.saved_id, len(s.undo), len(s.redo), s.path, s.name, s.revision,
            document.is_modified())


# ---- point 1: written, never changing the document -----------------------------------------

def test_point1_copy_written_after_a_change_without_changing_the_document(tmp_path, fast):
    original = _pdf(tmp_path, "rapport.pdf", e52_pdfs.healthy())
    before_bytes = original.read_bytes()
    document.open_path(str(original))
    time.sleep(1.6)
    assert _files() == [], "an unmodified document got a copy"
    _stamp()
    state = _state()
    _wait(lambda: (_rescue() / f"{secours.OWN}.json").exists(), what="the copy")
    assert _state() == state, "the copy changed the state of the document"
    assert original.read_bytes() == before_bytes
    assert sorted(_files()) == sorted(f"{secours.OWN}.{x}" for x in ("json", "lock", "pdf"))
    copy = pymupdf.open(_own_pdf())
    assert "AJOUT" in copy[0].get_text()
    meta = json.loads((_rescue() / f"{secours.OWN}.json").read_text(encoding="utf-8"))
    assert meta["name"] == "rapport.pdf" and meta["path"] == str(original) and meta["encrypted"] is False


def test_point1_copy_written_again_only_after_a_change(tmp_path, fast):
    document.open_path(str(_pdf(tmp_path, "a.pdf", e52_pdfs.healthy())))
    _stamp()
    _wait(lambda: (_rescue() / f"{secours.OWN}.json").exists(), what="the copy")
    first = _own_pdf().stat().st_mtime_ns, _read(_own_pdf())
    time.sleep(2.5)
    assert (_own_pdf().stat().st_mtime_ns, _read(_own_pdf())) == first, "rewritten without a change"
    _stamp("SECOND")
    _wait(lambda: _read(_own_pdf()) != first[1], what="the copy of the new state")
    assert "SECOND" in pymupdf.open(stream=_read(_own_pdf()), filetype="pdf")[0].get_text()


def test_point1_the_snapshot_never_waits_for_the_lock_of_the_document(tmp_path, monkeypatch):
    monkeypatch.setattr(secours, "DELAY", 1.0)
    document.open_path(str(_pdf(tmp_path, "a.pdf", e52_pdfs.healthy())))
    _stamp()
    held, free = threading.Event(), threading.Event()

    def hold():
        with document._lock:
            held.set()
            free.wait(10)

    t = threading.Thread(target=hold, daemon=True)
    t.start()
    held.wait(5)
    try:
        started = time.monotonic()
        assert secours.tick(now=time.monotonic() + 100) is False
        assert secours.tick(now=time.monotonic() + 200) is False
        assert time.monotonic() - started < 0.5, "tick waited for the lock"
        assert not _own_pdf().exists()
    finally:
        free.set()
        t.join(5)
    assert secours.tick(now=time.monotonic() + 300) is True
    assert _own_pdf().exists()
    secours.forget()


# ---- point 2: removed by save, close and the normal end -------------------------------------

def test_point2_save_by_the_route_removes_the_copy(tmp_path, fast):
    client = _client()
    original = _pdf(tmp_path, "a.pdf", e52_pdfs.healthy())
    assert client.post("/api/document/open-path", json={"path": str(original)}).status_code == 200
    _stamp()
    _wait(lambda: _own_pdf().exists(), what="the copy")
    r = client.post("/api/document/save", json={})
    assert r.status_code == 200, r.text
    assert _files() == [], "the copy stayed after « Enregistrer »"


def test_point2_close_and_the_end_of_a_tab_remove_the_copy(tmp_path, fast):
    from app.window import release_document

    for end in (document.close, lambda: vierge.close_document(discard=True), release_document):
        document.open_path(str(_pdf(tmp_path, "a.pdf", e52_pdfs.healthy())))
        _stamp()
        _wait(lambda: _own_pdf().exists(), what="the copy")
        end()
        assert _files() == [], f"the copy stayed after {end!r}"


def test_point2_undo_back_to_the_saved_state_removes_the_copy(tmp_path, fast):
    document.open_path(str(_pdf(tmp_path, "a.pdf", e52_pdfs.healthy())))
    _stamp()
    _wait(lambda: _own_pdf().exists(), what="the copy")
    document.undo()
    _wait(lambda: _files() == [], what="the removal once unmodified")


def test_point2_a_share_gets_no_copy_and_nothing_fails(tmp_path, fast, monkeypatch):
    assert secours.remote(Path("\\\\serveur\\partage\\EditeurPDF\\secours"))
    assert secours.remote(Path("\\\\?\\UNC\\serveur\\partage\\x"))
    assert not secours.remote(tmp_path)
    monkeypatch.setattr(secours, "remote", lambda _path: True)
    document.open_path(str(_pdf(tmp_path, "a.pdf", e52_pdfs.healthy())))
    _stamp()
    time.sleep(2.5)
    assert _files() == []
    assert document.is_modified()


# ---- point 4: two processes, a copy unreadable, a protected PDF --------------------------------

OTHER = r'''
import sys, time
from app.engine import document, secours
secours.DELAY = 1.0
document.open_path(sys.argv[1], password=(sys.argv[2] or None))
document.apply("stamp", lambda d: d[0].insert_text((72, 300), "AUTRE", fontsize=12))
deadline = time.monotonic() + 30
while not secours.tick() and time.monotonic() < deadline:
    time.sleep(0.2)
print(secours.OWN, flush=True)
sys.stdin.read()
'''


@contextlib.contextmanager
def _other_process(tmp_path: Path, pdf: Path, password: str = ""):
    script = tmp_path / "other_e52.py"
    script.write_text(OTHER, encoding="utf-8")
    env = dict(os.environ, PYTHONPATH=str(ROOT), EDITEUR_PDF_PREFERENCES=str(preferences_path()))
    assert "preferences-own" in env["EDITEUR_PDF_PREFERENCES"]
    proc = subprocess.Popen([_venv_python(), "-P", str(script), str(pdf), password], cwd=tmp_path,
                            env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    try:
        got = {}
        reader = threading.Thread(target=lambda: got.setdefault("line", proc.stdout.readline()), daemon=True)
        reader.start()
        reader.join(60)
        cid = got.get("line", b"").decode("ascii", "replace").strip()
        assert len(cid) == 16, f"the other process gave no id: {cid!r}"
        yield proc, cid
    finally:
        _kill_tree(proc)


def test_point4_a_live_copy_of_another_process_is_never_seen_taken_nor_thrown(tmp_path):
    pdf = _pdf(tmp_path, "autre.pdf", e52_pdfs.healthy())
    before = pdf.read_bytes()
    with _other_process(tmp_path, pdf) as (proc, cid):
        assert (_rescue() / f"{cid}.pdf").exists()
        assert secours.orphans() == []
        for call in (lambda: secours.take(cid), lambda: secours.throw(cid)):
            with pytest.raises(DocumentError) as refused:
                call()
            assert refused.value.code == "secours_taken"
        assert (_rescue() / f"{cid}.pdf").exists()
        _kill_tree(proc)
    copies = secours.orphans()
    assert [c["id"] for c in copies] == [cid]
    assert copies[0]["name"] == "autre.pdf" and copies[0]["readable"] and copies[0]["time"]
    info = secours.take(cid)
    assert info["modified"] and info["path"] == str(pdf) and info["name"] == "autre.pdf"
    assert not info["can_undo"]
    with document.locked() as doc:
        assert "AUTRE" in doc[0].get_text()
    assert pdf.read_bytes() == before, "the original was touched"
    assert not any(n.startswith(cid) for n in _files()), _files()
    with pytest.raises(DocumentError) as again:
        secours.take(cid)
    assert again.value.code == "secours_gone"
    document.close()


def test_point4_a_copy_taken_by_another_tab_is_refused(tmp_path):
    where = _rescue()
    where.mkdir(parents=True)
    cid = "0123456789abcdef"
    (where / f"{cid}.pdf").write_bytes(e52_pdfs.healthy())
    (where / f"{cid}.json").write_text(json.dumps({"name": "x.pdf", "path": None, "saved": "2026-11-29T10:00:00"}),
                                       encoding="utf-8")
    fd = secours._claim(cid, where)   # the other tab holds it while it takes it
    assert fd is not None
    try:
        assert secours.orphans() == []
        with pytest.raises(DocumentError) as refused:
            secours.take(cid)
        assert refused.value.code == "secours_taken"
    finally:
        secours._release(fd, where, cid)
    assert secours.take(cid)["modified"]
    document.close()
    assert _files() == []


def test_point4_an_unreadable_copy_is_proposed_as_such_and_fails_nothing(tmp_path):
    where = _rescue()
    where.mkdir(parents=True)
    bad, broken = "aaaaaaaaaaaaaaaa", "bbbbbbbbbbbbbbbb"
    (where / f"{bad}.pdf").write_bytes(b"%PDF-1.7 not a pdf at all")
    (where / f"{bad}.json").write_text(json.dumps({"name": "abime.pdf", "path": None}), encoding="utf-8")
    (where / f"{broken}.pdf").write_bytes(e52_pdfs.healthy())
    (where / f"{broken}.json").write_text("{ not json", encoding="utf-8")
    copies = {c["id"]: c for c in secours.orphans()}
    assert set(copies) == {bad, broken}
    assert not copies[bad]["readable"] and not copies[broken]["readable"]
    client = _client()
    for cid in (bad, broken):
        r = client.post("/api/secours/take", json={"id": cid})
        assert r.status_code == 422 and r.json()["error"] == "secours_unreadable", r.text
    assert client.get("/api/document").json() == {"open": False}
    for bad_id in ("../../x", "ABCDEF0123456789", "", None):
        r = client.post("/api/secours/take", json={"id": bad_id})
        assert r.status_code in (404, 422), r.text
    r = client.post("/api/secours/throw", json={"id": bad})
    assert r.status_code == 200 and [c["id"] for c in r.json()["copies"]] == [broken]
    client.post("/api/secours/throw", json={"id": broken})
    assert _files() == []


def test_point4_a_protected_pdf_keeps_its_encryption_and_no_password_is_written(tmp_path):
    pdf = _pdf(tmp_path, "secret.pdf", e52_pdfs.protected())
    pw = e52_pdfs.PASSWORD
    with _other_process(tmp_path, pdf, pw) as (proc, cid):
        _kill_tree(proc)
    for name in _files():
        data = (_rescue() / name).read_bytes()
        for form in (pw.encode("utf-8"), pw.encode("utf-16-le"), pw.encode("utf-16-be")):
            assert form not in data, f"the password is in {name}"
    copy = pymupdf.open(_rescue() / f"{cid}.pdf")
    assert copy.needs_pass, "the copy of a protected PDF is in clear"
    assert secours.orphans()[0]["encrypted"] is True
    for given, code in ((None, "password_required"), ("faux", "wrong_password")):
        with pytest.raises(DocumentError) as refused:
            secours.take(cid, password=given)
        assert refused.value.code == code
        assert (_rescue() / f"{cid}.pdf").exists()
    info = secours.take(cid, password=pw)
    assert info["modified"] and info["encrypted"] and info["path"] == str(pdf)
    document.close()


def _left_copy(cid: str = "0123456789abcdef", name: str = "repris.pdf") -> str:
    where = _rescue()
    where.mkdir(parents=True, exist_ok=True)
    (where / f"{cid}.pdf").write_bytes(e52_pdfs.healthy())
    (where / f"{cid}.json").write_text(json.dumps({"name": name, "path": None, "saved": "2026-11-29T10:00:00"}),
                                       encoding="utf-8")
    return cid


def test_b02_a_copy_taken_is_on_the_disk_at_once_as_the_copy_of_this_process(tmp_path):
    """52/B02: « Reprendre » never leaves the work taken without a copy, not even for a tick."""
    secours.start()  # forget on every close, as the routes do
    cid = _left_copy()
    left = (_rescue() / f"{cid}.pdf").read_bytes()
    secours.take(cid)
    try:
        own = secours.OWN
        assert not any(n.startswith(cid) for n in _files()), _files()
        assert (_rescue() / f"{own}.pdf").read_bytes() == left, _files()
        meta = json.loads((_rescue() / f"{own}.json").read_text(encoding="utf-8"))
        assert meta["name"] == "repris.pdf" and meta["encrypted"] is False
        assert secours.orphans() == [], "the copy adopted is proposed as left"
        assert secours.tick() is False, "the copy adopted is written again for nothing"
    finally:
        document.close()
    assert _files() == [], "« Fermer » after « Reprendre » leaves a copy"


def test_b02_a_refused_or_failed_taking_never_removes_the_copy_left(tmp_path, monkeypatch):
    """52/B02: unsaved_changes, a writing that fails: the copy left stays."""
    secours.start()
    other = _pdf(tmp_path, "ouvert.pdf", e52_pdfs.healthy())
    cid = _left_copy()
    document.open_path(str(other))
    _stamp()
    try:
        with pytest.raises(DocumentError) as refused:
            secours.take(cid)
        assert refused.value.code == "unsaved_changes"
        assert {f"{cid}.pdf", f"{cid}.json"} <= set(_files()), _files()
        document.close()
        secours.forget()

        def fails(*_args, **_kwargs):
            raise PermissionError("refused by the system")

        with monkeypatch.context() as patched:  # never undo() the fixture of the preferences
            patched.setattr(secours, "_write_file", fails)
            assert secours.take(cid)["modified"]
        assert {f"{cid}.pdf", f"{cid}.json"} <= set(_files()), (
            f"the copy left was removed though its content is nowhere else: {_files()}")
    finally:
        document.close()
        secours.forget()


# ---- point 5: « Enregistrer une copie » ------------------------------------------------------

def test_point5_a_copy_changes_nothing_of_the_document(tmp_path):
    original = _pdf(tmp_path, "a.pdf", e52_pdfs.healthy())
    before = original.read_bytes()
    document.open_path(str(original))
    _stamp("COPIE")
    s = document._s
    state = (_state(), s.source, s.origin, list(s.page_revs))
    target = tmp_path / "copie.pdf"
    info = document.save(str(target), copy=True)
    assert (_state(), s.source, s.origin, list(s.page_revs)) == state
    assert info["path"] == str(original) and info["modified"] and info["can_undo"]
    assert "COPIE" in pymupdf.open(target)[0].get_text()
    assert original.read_bytes() == before
    for path, code in ((str(original), "copy_is_document"), (None, "copy_is_document"),
                       (str(target), "file_exists"), (str(tmp_path / "x.txt"), "not_pdf_path"),
                       (str(tmp_path), "is_directory")):
        with pytest.raises(DocumentError) as refused:
            document.save(path, copy=True)
        assert refused.value.code == code, path
    assert original.read_bytes() == before
    document.save(str(target), overwrite=True, copy=True)
    assert _state() == state[0]


def test_point5_the_route_takes_copy_and_keeps_the_copy_of_rescue(tmp_path, fast):
    client = _client()
    original = _pdf(tmp_path, "a.pdf", e52_pdfs.healthy())
    client.post("/api/document/open-path", json={"path": str(original)})
    _stamp()
    _wait(lambda: _own_pdf().exists(), what="the copy")
    target = tmp_path / "copie.pdf"
    r = client.post("/api/document/save", json={"path": str(target), "copy": True})
    assert r.status_code == 200, r.text
    assert r.json()["path"] == str(original) and r.json()["modified"]
    assert target.exists() and _own_pdf().exists(), "a copy is no « Enregistrer »"
    r = client.post("/api/document/save", json={"path": str(original), "copy": True})
    assert r.status_code == 400 and r.json()["error"] == "copy_is_document"


def test_point5_a_protected_pdf_copy_keeps_its_protection(tmp_path):
    document.open_bytes(e52_pdfs.protected(), name="secret.pdf", password=e52_pdfs.PASSWORD)
    _stamp()
    target = tmp_path / "copie.pdf"
    document.save(str(target), copy=True)
    assert pymupdf.open(target).needs_pass


# ---- point 6: the name proposed ------------------------------------------------------------

@pytest.mark.parametrize("data, name, path, expected", [
    ("healthy", vierge.NAME, None, "2026-11-29 Rapport annuel 2026.pdf"),
    ("healthy", "document.pdf", None, "2026-11-29 Rapport annuel 2026.pdf"),
    ("no_text", vierge.NAME, None, "Sans titre.pdf"),
    ("no_text", "document.pdf", None, "Sans titre.pdf"),
    ("healthy", "facture.pdf", None, "facture.pdf"),
    ("healthy", None, "chemin", "rapport.pdf"),
])
def test_point6_name_proposed(tmp_path, data, name, path, expected):
    raw = getattr(e52_pdfs, data)()
    if path:
        document.open_path(str(_pdf(tmp_path, "rapport.pdf", raw)))
    else:
        document.open_bytes(raw, name=name)
    assert secours.suggested_name(TODAY) == expected


def test_point6_first_line_cleaned_and_bounded(tmp_path):
    document.open_bytes(e52_pdfs.untitled_long_line(), name=vierge.NAME)
    name = secours.suggested_name(TODAY)
    assert name.startswith("2026-11-29 Devis client Durand urgent a b c d e f tres long")
    assert name.endswith(".pdf") and not any(c in name for c in '<>:"/\\|?*')
    assert len(name) <= len("2026-11-29 ") + secours.MAX_TITLE + len(".pdf")
    assert not name[:-4].endswith((" ", "."))
    # cut on a word: the title is a start of the cleaned line, followed by a space
    title = name[len("2026-11-29 "):-len(".pdf")]
    full = " ".join(("Devis client Durand urgent a b c d e f " + "tres long " * 15).split())
    assert full.startswith(title) and full[len(title)] == " " and len(title) <= 60


def test_point6_the_bound_is_60():
    assert secours.MAX_TITLE == 60


@pytest.mark.parametrize("text, expected", [
    ("CON", ""), ("nul", ""), ("COM1.txt", ""), ("LPT9", ""), ("COM10", "COM10"),
    ("Titre. . ", "Titre"), ("a\x00b\tc\x1fd", "a b c d"), ("  ", ""), ("???", ""),
    ("x" * 200, "x" * 60), (None, ""),
    ("mot " * 30, " ".join(["mot"] * 15)), ("a" * 58 + " bcdef", "a" * 58),
    ("abc " + "d" * 70, "abc"), ("Fin. " + "y" * 60, "Fin"), ("Fin " + "y" * 56, "Fin " + "y" * 56),
    ("CON.pdf", ""), ("aux.tar.gz", ""), ("AUX " + "z" * 60, ""), ("Prn ", ""),
])
def test_point6_clean_title(text, expected):
    assert secours.clean_title(text) == expected


def test_point6_route_of_the_name():
    client = _client()
    client.post("/api/blank", json={})
    r = client.get("/api/secours/name")
    assert r.status_code == 200 and r.json()["name"] == "Sans titre.pdf"


# ---- point 7: the journal ------------------------------------------------------------------

def _journal_bytes() -> bytes:
    where = preferences_path().parent
    return b"".join((where / n).read_bytes() for n in (journal.NAME, journal.OLD_NAME) if (where / n).exists())


def test_point7_an_exception_of_a_route_writes_a_dated_line_and_nothing_sensitive(tmp_path, monkeypatch):
    client = _client()
    document.open_bytes(e52_pdfs.with_field(), name="formulaire.pdf")
    secret = f"{e52_pdfs.FIELD_VALUE} {e52_pdfs.PASSWORD}"

    def broken(*_a, **_k):
        raise RuntimeError(secret)

    monkeypatch.setattr(document, "render_png", broken)
    bare = TestClient(create_app(token=TOKEN, port=PORT), base_url=f"http://127.0.0.1:{PORT}",
                      raise_server_exceptions=False)   # the token in the query, as an <img> sends it
    r = bare.get(f"/api/document/page/0.png?zoom=1&token={TOKEN}")
    assert r.status_code == 500 and r.text == "Internal Server Error"
    text = _journal_bytes().decode("utf-8")
    lines = text.splitlines()
    assert len(lines) == 1, text
    stamp, kind, where, frames = lines[0].split("\t")
    assert time.strptime(stamp, "%Y-%m-%d %H:%M:%S")
    assert kind == "RuntimeError" and where == "GET /api/document/page/0.png"
    assert frames.startswith("tests/") is False and "app/routes/document.py:" in frames
    data = _journal_bytes()
    for needle in (e52_pdfs.FIELD_VALUE, e52_pdfs.PASSWORD, TOKEN, "zoom="):
        assert needle.encode() not in data, needle


def test_point7_an_operation_failed_writes_its_cause_never_its_message(monkeypatch):
    from app.engine import pages

    client = _client()
    document.open_bytes(e52_pdfs.with_field(), name="formulaire.pdf")

    def failing(*_a, **_k):
        def fn(_doc):
            raise ValueError(e52_pdfs.FIELD_VALUE)
        return document.apply("rotate", fn)

    monkeypatch.setattr(pages, "rotate", failing)
    r = client.post("/api/pages/rotate", json={"all": True, "delta": 90})
    assert r.status_code == 422 and r.json()["error"] == "operation_failed"
    line = _journal_bytes().decode("utf-8")
    assert "\tOperationFailed(ValueError)\tPOST /api/pages/rotate\t" in line
    assert e52_pdfs.FIELD_VALUE not in line and "app/engine/document.py:" in line


def test_point7_a_refusal_of_the_user_writes_nothing(tmp_path):
    client = _client()
    assert client.post("/api/document/open-path", json={"path": str(tmp_path / "absent.pdf")}).status_code == 404
    assert client.post("/api/document/save", json={}).status_code == 409
    assert _journal_bytes() == b""


def test_point7_two_files_turn_and_stay_bounded(monkeypatch):
    monkeypatch.setattr(journal, "MAX_FILE", 600)
    for i in range(60):
        assert journal.record(KeyError("x"), "GET", f"/api/e52/{i}")
    where = preferences_path().parent
    sizes = [(where / n).stat().st_size for n in (journal.NAME, journal.OLD_NAME)]
    assert all(0 < s <= 600 for s in sizes), sizes
    assert "/api/e52/59" in (where / journal.NAME).read_text(encoding="utf-8")
    assert sorted(p.name for p in where.glob("journal*")) == ["journal.1.txt", "journal.lock", "journal.txt"]


HOLDER = r'''
import os, sys, time
from app.engine import journal
journal.folder().mkdir(parents=True, exist_ok=True)
fd = os.open(journal.folder() / journal.LOCK_NAME, os.O_RDWR | os.O_CREAT | getattr(os, "O_BINARY", 0))
journal.lock_fd(fd)
print("held", flush=True)
sys.stdin.read()
'''


def test_point7_the_lock_is_shared_by_the_processes_and_never_fails_a_request(tmp_path, monkeypatch):
    script = tmp_path / "holder_e52.py"
    script.write_text(HOLDER, encoding="utf-8")
    env = dict(os.environ, PYTHONPATH=str(ROOT), EDITEUR_PDF_PREFERENCES=str(preferences_path()))
    proc = subprocess.Popen([_venv_python(), "-P", str(script)], cwd=tmp_path, env=env,
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    try:
        assert proc.stdout.readline().strip() == b"held"
        monkeypatch.setattr(journal, "LOCK_WAIT", 0.3)
        started = time.monotonic()
        assert journal.record(KeyError("x"), "GET", "/api/x") is False
        assert time.monotonic() - started < 2
        assert not (preferences_path().parent / journal.NAME).exists()
    finally:
        _kill_tree(proc)
    assert journal.record(KeyError("x"), "GET", "/api/x") is True


def test_point7_a_journal_that_cannot_be_written_never_fails_the_request(monkeypatch):
    client = _client()
    monkeypatch.setattr(journal, "_locked", lambda: (_ for _ in ()).throw(OSError("disk full")))
    monkeypatch.setattr(document, "info", lambda: 1 / 0)
    assert client.get("/api/document").status_code == 500


# ---- point 8: the routes of the two buttons -------------------------------------------------

def test_point8_open_and_clear_work_without_a_journal(monkeypatch):
    opened = []
    monkeypatch.setattr(journal, "open_with_system", opened.append)
    client = _client()
    where = preferences_path().parent
    assert not (where / journal.NAME).exists()
    r = client.post("/api/journal/clear", json={})
    assert r.status_code == 200 and r.json() == {"cleared": True}
    r = client.post("/api/journal/open", json={})
    assert r.status_code == 200 and opened == [str(where / journal.NAME)]
    assert (where / journal.NAME).read_bytes() == b""
    journal.record(KeyError("x"), "GET", "/x")
    (where / journal.OLD_NAME).write_text("old\n", encoding="utf-8")
    assert client.post("/api/journal/clear", json={}).status_code == 200
    assert not (where / journal.NAME).exists() and not (where / journal.OLD_NAME).exists()


# ---- point 9: the sweep of the temporaries ---------------------------------------------------

def _old(path: Path, days: float = 2) -> Path:
    stamp = time.time() - days * 24 * 3600
    os.utime(path, (stamp, stamp))
    return path


def test_point9_sweep_removes_old_temporaries_only(tmp_path):
    folder = tmp_path / "docs"
    folder.mkdir()
    old = folder / ".~old1.tmp"
    old.write_bytes(b"x")
    _old(old)
    recent = folder / ".~recent.tmp"
    recent.write_bytes(b"x")
    others = [folder / n for n in ("x.~a.tmp", ".~b.txt", "~c.tmp", ".~d.tmp.bak", "rapport.pdf")]
    for p in others:
        p.write_bytes(b"x")
        _old(p)
    sub = folder / "sous"
    sub.mkdir()
    deep = sub / ".~deep.tmp"
    deep.write_bytes(b"x")
    _old(deep)
    a_dir = folder / ".~dossier.tmp"
    a_dir.mkdir()
    _old(a_dir)
    held = folder / ".~held.tmp"
    held.write_bytes(b"x")
    _old(held)
    link = folder / ".~link.tmp"
    target = folder / "cible.bin"
    target.write_bytes(b"cible")
    _old(target)
    try:
        os.symlink(target, link)
        _old_link = True
        os.utime(link, (time.time() - 3 * 86400,) * 2, follow_symlinks=False)
    except (OSError, NotImplementedError):
        _old_link = False
    with open(held, "rb"):   # another program holds it: Windows refuses the removal
        removed = secours.sweep(str(folder))
    assert ".~old1.tmp" in removed and not old.exists()
    assert recent.exists() and deep.exists() and a_dir.is_dir() and target.exists()
    assert all(p.exists() for p in others)
    if os.name == "nt":
        assert held.exists() and ".~held.tmp" not in removed
    if _old_link:
        assert link.is_symlink() and ".~link.tmp" not in removed


def test_point9_a_folder_that_cannot_be_read_fails_nothing(tmp_path):
    assert secours.sweep(str(tmp_path / "absent")) == []
    secours.sweep_soon(None)
    secours.sweep_soon(str(tmp_path / "absent" / "a.pdf"))


def test_point9_opening_and_saving_by_the_routes_sweep_the_folder(tmp_path):
    client = _client()
    original = _pdf(tmp_path, "a.pdf", e52_pdfs.healthy())
    first = tmp_path / ".~one.tmp"
    first.write_bytes(b"x")
    _old(first)
    assert client.post("/api/document/open-path", json={"path": str(original)}).status_code == 200
    _wait(lambda: not first.exists(), what="the sweep at the opening")
    second = tmp_path / ".~two.tmp"
    second.write_bytes(b"x")
    _old(second)
    _stamp()
    assert client.post("/api/document/save", json={}).status_code == 200
    _wait(lambda: not second.exists(), what="the sweep at the save")


# ---- point 10: the truncated PDF -------------------------------------------------------------

def test_point10_info_says_a_truncated_pdf_was_repaired():
    assert document.open_bytes(e52_pdfs.truncated(), name="coupe.pdf")["repaired"] is True
    assert document.open_bytes(e52_pdfs.healthy(), name="sain.pdf", discard=True)["repaired"] is False
    document.close()
    assert document.info() == {"open": False}

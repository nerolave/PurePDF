"""Engine and server of step 01: open, save, encryption, undo, lock, access guard."""

from __future__ import annotations

import os
import threading

import pymupdf
import pytest
from fastapi.testclient import TestClient

from app.engine import document
from app.server import create_app
from fixtures import e01_pdfs

TOKEN = "test-token-123"
PORT = 8765


def _client(host: str = f"127.0.0.1:{PORT}") -> TestClient:
    return TestClient(create_app(token=TOKEN, port=PORT), base_url=f"http://{host}")


def _write(tmp_path, name: str, data: bytes) -> str:
    path = tmp_path / name
    path.write_bytes(data)
    return str(path)


def _text(path_or_doc) -> str:
    doc = path_or_doc if isinstance(path_or_doc, pymupdf.Document) else pymupdf.open(path_or_doc)
    return "".join(page.get_text() for page in doc)


def _stamp(text="ADDED"):
    document.apply("stamp", lambda d: d[0].insert_text((72, 300), text, fontsize=12))


# ---- open ---------------------------------------------------------------------

def test_open_bytes_and_path(tmp_path):
    info = document.open_bytes(e01_pdfs.multi_page_pdf(), name="trois.pdf")
    assert info["name"] == "trois.pdf" and info["page_count"] == 3 and info["path"] is None
    path = _write(tmp_path, "un.pdf", e01_pdfs.simple_pdf())
    info = document.open_path(path)
    assert info["path"] == os.path.abspath(path) and info["page_count"] == 1
    assert not info["modified"] and not info["can_undo"]


def test_original_file_is_not_locked(tmp_path):
    path = _write(tmp_path, "libre.pdf", e01_pdfs.simple_pdf())
    document.open_path(path)
    os.replace(_write(tmp_path, "autre.pdf", e01_pdfs.multi_page_pdf()), path)
    os.remove(path)


def test_not_pdf_keeps_current_document(tmp_path):
    document.open_bytes(e01_pdfs.multi_page_pdf(), name="garde.pdf")
    for data in (e01_pdfs.not_pdf(), b"", b"%PDF-1.7 broken"):
        with pytest.raises(document.DocumentError) as err:
            document.open_bytes(data, name="faux.pdf")
        assert err.value.code == "not_pdf"
    info = document.info()
    assert info["name"] == "garde.pdf" and info["page_count"] == 3


def test_password_required_wrong_then_right():
    data = e01_pdfs.encrypted_pdf()
    with pytest.raises(document.DocumentError) as err:
        document.open_bytes(data, name="c.pdf")
    assert err.value.code == "password_required"
    with pytest.raises(document.DocumentError) as err:
        document.open_bytes(data, name="c.pdf", password="wrong")
    assert err.value.code == "wrong_password"
    assert document.info() == {"open": False}
    info = document.open_bytes(data, name="c.pdf", password=e01_pdfs.PASSWORD)
    assert info["encrypted"] and info["page_count"] == 1


def test_signed_pdf_is_flagged():
    assert document.open_bytes(e01_pdfs.signed_pdf())["signed"] is True
    assert document.open_bytes(e01_pdfs.simple_pdf())["signed"] is False


def test_unsaved_changes_need_discard():
    document.open_bytes(e01_pdfs.simple_pdf("premier"), name="a.pdf")
    _stamp()
    with pytest.raises(document.DocumentError) as err:
        document.open_bytes(e01_pdfs.multi_page_pdf(), name="b.pdf")
    assert err.value.code == "unsaved_changes"
    assert document.info()["name"] == "a.pdf" and document.info()["modified"]
    assert document.open_bytes(e01_pdfs.multi_page_pdf(), name="b.pdf", discard=True)["name"] == "b.pdf"


# ---- save ---------------------------------------------------------------------

def test_save_writes_changes_and_clears_modified(tmp_path):
    path = _write(tmp_path, "doc.pdf", e01_pdfs.simple_pdf())
    document.open_path(path)
    _stamp("MODIFIED")
    assert document.info()["modified"]
    info = document.save()
    assert not info["modified"]
    assert "MODIFIED" in _text(path)
    assert sorted(os.listdir(tmp_path)) == ["doc.pdf"]


def test_save_failure_keeps_original_and_no_temp(tmp_path, monkeypatch):
    path = _write(tmp_path, "intact.pdf", e01_pdfs.simple_pdf())
    original = open(path, "rb").read()
    document.open_path(path)
    _stamp()

    def failing_replace(src, dst):
        raise OSError("disk full (simulated)")

    monkeypatch.setattr(document.os, "replace", failing_replace)
    with pytest.raises(document.DocumentError) as err:
        document.save()
    assert err.value.code == "save_failed"
    assert open(path, "rb").read() == original
    assert os.listdir(tmp_path) == ["intact.pdf"]
    assert document.info()["modified"]


def test_save_failure_while_writing(tmp_path, monkeypatch):
    path = _write(tmp_path, "intact.pdf", e01_pdfs.simple_pdf())
    original = open(path, "rb").read()
    document.open_path(path)
    real_save = pymupdf.Document.save

    def half_save(self, filename, *args, **kwargs):
        result = real_save(self, filename, *args, **kwargs)
        if not isinstance(filename, str):  # tobytes() saves to memory
            return result
        with open(filename, "r+b") as fh:
            fh.truncate(10)
        raise RuntimeError("crash while writing (simulated)")

    monkeypatch.setattr(pymupdf.Document, "save", half_save)
    with pytest.raises(document.DocumentError):
        document.save()
    assert open(path, "rb").read() == original
    assert os.listdir(tmp_path) == ["intact.pdf"]


@pytest.mark.parametrize("where", ["mkstemp", "copy"])
def test_save_failure_before_writing(tmp_path, monkeypatch, where):
    """Folder not writable or copy of the document failing: same refusal, nothing left."""
    path = _write(tmp_path, "intact.pdf", e01_pdfs.simple_pdf())
    original = open(path, "rb").read()
    document.open_path(path)
    _stamp()
    opened = []
    real_open = pymupdf.open

    def tracking_open(*args, **kwargs):
        doc = real_open(*args, **kwargs)
        opened.append(doc)
        return doc

    def failing(*args, **kwargs):
        raise PermissionError("access denied (simulated)")

    monkeypatch.setattr(document.pymupdf, "open", tracking_open)
    if where == "mkstemp":
        monkeypatch.setattr(document.tempfile, "mkstemp", failing)
    else:
        monkeypatch.setattr(pymupdf.Document, "tobytes", failing)
    with pytest.raises(document.DocumentError) as err:
        document.save()
    assert err.value.code == "save_failed"
    assert open(path, "rb").read() == original
    assert os.listdir(tmp_path) == ["intact.pdf"]
    assert all(doc.is_closed for doc in opened)
    monkeypatch.undo()
    assert document.info()["modified"]


def test_save_as_rules(tmp_path):
    document.open_bytes(e01_pdfs.simple_pdf(), name="octets.pdf")
    with pytest.raises(document.DocumentError) as err:
        document.save()
    assert err.value.code == "needs_path"
    for bad, code in ((str(tmp_path / "sans_extension"), "not_pdf_path"),
                      (str(tmp_path), "is_directory"),
                      (str(tmp_path / "absent" / "x.pdf"), "folder_not_found")):
        with pytest.raises(document.DocumentError) as err:
            document.save(bad)
        assert err.value.code == code
    other = _write(tmp_path, "existant.pdf", b"keep me")
    with pytest.raises(document.DocumentError) as err:
        document.save(other)
    assert err.value.code == "file_exists"
    assert open(other, "rb").read() == b"keep me"
    document.save(other, overwrite=True)
    assert _text(other).strip() == "Bonjour"
    # Its own file is not "another existing file".
    _stamp()
    document.save(other)
    assert "ADDED" in _text(other)


def test_encrypted_pdf_stays_encrypted(tmp_path):
    document.open_bytes(e01_pdfs.encrypted_pdf(), name="c.pdf", password=e01_pdfs.PASSWORD)
    _stamp("CHANGED")
    # undo then redo before saving: the document comes from an undo snapshot (encrypted
    # like the file since step 16)
    document.undo()
    document.redo()
    target = str(tmp_path / "chiffre.pdf")
    document.save(target)
    written = pymupdf.open(target)
    assert written.needs_pass
    assert written.authenticate("wrong") == 0
    assert written.authenticate(e01_pdfs.PASSWORD)
    assert "AES" in written.metadata["encryption"] and "256" in written.metadata["encryption"]
    assert "CHANGED" in _text(written)
    # The owner password stays unknown to the user password holder.
    again = pymupdf.open(target)
    assert again.authenticate(e01_pdfs.PASSWORD) & 4 == 0


def test_restrictions_only_pdf_asks_before_removing_them(tmp_path):
    """Step 16 (decision of the human, 2026-11-16): the same scenario, a new answer. A PDF
    with restrictions only is saved without any refusal nor question, and keeps them:
    its owner password, unknown to the application, still gives every right, and no
    password opens a file that had none. ``confirm_unprotect`` removes nothing."""
    path = _write(tmp_path, "restreint.pdf", e01_pdfs.restricted_pdf())
    with pymupdf.open(path) as original:
        permissions = original.permissions
        encrypt = original.xref_get_key(-1, "Encrypt")
    assert document.open_path(path)["unknown_owner"]
    _stamp()
    document.save()  # no would_remove_protection any more
    assert "ADDED" in _text(path)
    for confirm in (False, True):
        with pymupdf.open(path) as written:
            assert not written.needs_pass and written.permissions == permissions
            assert written.xref_get_key(-1, "Encrypt") == encrypt
            assert "AES" in written.metadata["encryption"]
        with pymupdf.open(path) as written:
            assert written.authenticate(e01_pdfs.OWNER_PASSWORD) & 4
        with pymupdf.open(path) as written:
            assert written.authenticate("wrong") == 0
        if not confirm:
            _stamp("AGAIN")
            document.save(confirm_unprotect=True)  # kept for the route, no effect
            assert "AGAIN" in _text(path)
    assert document.info()["unknown_owner"]


# ---- undo, redo, apply -----------------------------------------------------------

def test_undo_redo_and_new_operation_clears_redo():
    document.open_bytes(e01_pdfs.simple_pdf(), name="u.pdf")
    document.apply("add", lambda d: d.new_page())
    document.apply("add", lambda d: d.new_page())
    assert document.info()["page_count"] == 3
    assert document.undo()["page_count"] == 2
    info = document.undo()
    assert info["page_count"] == 1 and not info["can_undo"] and info["can_redo"]
    assert not info["modified"]
    with pytest.raises(document.DocumentError) as err:
        document.undo()
    assert err.value.code == "nothing_to_undo"
    assert document.redo()["page_count"] == 2
    document.apply("stamp", lambda d: d[0].insert_text((72, 300), "X"))
    info = document.info()
    assert not info["can_redo"] and info["page_count"] == 2
    with pytest.raises(document.DocumentError) as err:
        document.redo()
    assert err.value.code == "nothing_to_redo"


def test_modified_follows_saved_state(tmp_path):
    path = _write(tmp_path, "m.pdf", e01_pdfs.simple_pdf())
    document.open_path(path)
    document.apply("add", lambda d: d.new_page())
    document.save()
    assert not document.info()["modified"]
    assert document.undo()["modified"]
    assert not document.redo()["modified"]


def test_failing_operation_restores_document():
    document.open_bytes(e01_pdfs.multi_page_pdf(), name="f.pdf")
    before = _text(document._s.doc)

    def broken(d):
        d.new_page()
        d[0].insert_text((72, 400), "HALF")
        raise ValueError("boom")

    with pytest.raises(document.OperationFailed) as err:
        document.apply("broken", broken)
    assert err.value.code == "operation_failed" and "boom" in err.value.detail
    info = document.info()
    assert info["page_count"] == 3 and not info["modified"] and not info["can_undo"]
    assert _text(document._s.doc) == before


def test_before_save_hook_runs_on_copy_only(tmp_path):
    seen = []

    def hook(doc):
        seen.append(doc.page_count)
        doc.set_metadata({**doc.metadata, "subject": "hooked"})

    unregister = document.before_save(hook)
    try:
        document.open_bytes(e01_pdfs.simple_pdf(), name="h.pdf")
        _stamp()
        target = str(tmp_path / "h.pdf")
        document.save(target)
        assert seen == [1]
        assert pymupdf.open(target).metadata["subject"] == "hooked"
        assert document._s.doc.metadata["subject"] != "hooked"
        assert document.undo()["can_redo"]
    finally:
        unregister()


def test_lock_serialises_concurrent_operations():
    document.open_bytes(e01_pdfs.simple_pdf(), name="c.pdf")
    errors = []

    def worker(n):
        try:
            for _ in range(5):
                document.apply(f"add-{n}", lambda d: d.new_page())
                document.render_png(0, 0.2)
                document.info()
        except Exception as exc:  # pragma: no cover - reported below
            errors.append(exc)

    threads = [threading.Thread(target=worker, args=(n,)) for n in range(6)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert not errors
    info = document.info()
    assert info["page_count"] == 31
    assert len(document._s.undo) == 30
    for _ in range(30):
        document.undo()
    assert document.info()["page_count"] == 1


def test_lock_keeps_an_operation_whole_against_a_concurrent_undo():
    """An undo sent while an operation runs waits for it, then undoes that operation."""
    import time

    document.open_bytes(e01_pdfs.simple_pdf(), name="c.pdf")
    document.apply("first", lambda d: d.new_page())
    started = threading.Event()

    def slow(d):
        d.new_page()
        started.set()
        time.sleep(0.3)  # releases the GIL: a second thread could run here
        d.new_page()

    errors = []

    def run_slow():
        try:
            document.apply("slow", slow)
        except Exception as exc:
            errors.append(exc)

    worker = threading.Thread(target=run_slow)
    worker.start()
    started.wait(5)
    info = document.undo()
    worker.join()
    assert not errors
    assert info["page_count"] == 2
    assert [n for n, *_ in document._s.undo] == ["first"]
    assert [n for n, *_ in document._s.redo] == ["slow"]
    assert document.redo()["page_count"] == 4


def test_concurrent_requests_through_the_api():
    client = _client()
    headers = {"X-Editor-Token": TOKEN}
    client.post("/api/document/open-file", files={"file": ("c.pdf", e01_pdfs.simple_pdf())},
                headers=headers)
    errors = []

    def worker():
        try:
            for _ in range(5):
                r = client.post("/api/document/undo", headers=headers)
                assert r.status_code in (200, 409)
                r = client.get("/api/document/page/0.png?zoom=0.3", headers=headers)
                assert r.status_code == 200
        except Exception as exc:  # pragma: no cover
            errors.append(exc)

    for _ in range(3):
        document.apply("add", lambda d: d.new_page())
    threads = [threading.Thread(target=worker) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert not errors
    info = document.info()
    assert info["page_count"] == 1 and len(document._s.redo) == 3


# ---- access guard -----------------------------------------------------------------

def test_api_requires_token_and_local_host(tmp_path):
    good = {"X-Editor-Token": TOKEN}
    client = _client()
    assert client.get("/api/document", headers=good).status_code == 200
    assert client.get("/api/document").status_code == 403
    assert client.get("/api/document", headers={"X-Editor-Token": "wrong"}).status_code == 403
    assert client.get("/api/modules").status_code == 403
    assert _client(f"localhost:{PORT}").get("/api/document", headers=good).status_code == 200
    for host in ("evil.example:8765", "127.0.0.1:9999", f"127.0.0.1.evil.example:{PORT}"):
        assert _client(host).get("/api/document", headers=good).status_code == 403
        assert _client(host).get("/").status_code == 403


def test_refused_requests_have_no_effect(tmp_path):
    path = _write(tmp_path, "cible.pdf", e01_pdfs.simple_pdf())
    pdf = e01_pdfs.multi_page_pdf()
    for client, headers in ((_client(), {}), (_client("evil.example:8765"), {"X-Editor-Token": TOKEN})):
        r = client.post("/api/document/open-file", files={"file": ("x.pdf", pdf)}, headers=headers)
        assert r.status_code == 403
        r = client.post("/api/document/open-path", json={"path": path}, headers=headers)
        assert r.status_code == 403
        assert document.info() == {"open": False}
    document.open_bytes(pdf, name="x.pdf")
    target = str(tmp_path / "nouveau.pdf")
    for client, headers in ((_client(), {}), (_client("evil.example:8765"), {"X-Editor-Token": TOKEN})):
        r = client.post("/api/document/save", json={"path": target}, headers=headers)
        assert r.status_code == 403
    assert not os.path.exists(target)
    assert sorted(os.listdir(tmp_path)) == ["cible.pdf"]


def test_query_token_only_for_page_images():
    client = _client()
    client.post("/api/document/open-file", files={"file": ("x.pdf", e01_pdfs.simple_pdf())},
                headers={"X-Editor-Token": TOKEN})
    assert client.get(f"/api/document/page/0.png?token={TOKEN}").status_code == 200
    assert client.get(f"/api/document/page/0.png?token=bad").status_code == 403
    assert client.get(f"/api/document?token={TOKEN}").status_code == 403
    assert client.post(f"/api/document/undo?token={TOKEN}").status_code == 403


def test_api_open_and_errors_over_http():
    client = _client()
    h = {"X-Editor-Token": TOKEN}
    r = client.post("/api/document/open-file", files={"file": ("t.txt", e01_pdfs.not_pdf())}, headers=h)
    assert r.status_code == 400 and r.json()["error"] == "not_pdf"
    r = client.post("/api/document/open-file", files={"file": ("c.pdf", e01_pdfs.encrypted_pdf())},
                    data={"password": "nope"}, headers=h)
    assert r.status_code == 401 and r.json()["error"] == "wrong_password"
    r = client.post("/api/document/open-file", files={"file": ("c.pdf", e01_pdfs.encrypted_pdf())},
                    data={"password": e01_pdfs.PASSWORD}, headers=h)
    assert r.status_code == 200 and r.json()["name"] == "c.pdf"
    assert client.get("/api/document/page/5.png", headers=h).status_code == 404
    assert client.get("/api/document/page/0.png", headers=h).headers["content-type"] == "image/png"


def test_static_files_only_by_simple_name():
    client = _client()
    assert client.get("/static/core.js").status_code == 200
    assert client.get("/static/core.js").headers["content-type"].startswith("text/javascript")
    for bad in ("/static/..%5Cserver.py", "/static/../server.py", "/static/server.py",
                "/static/.hidden.js"):
        assert client.get(bad).status_code == 404


# ---- save rules: nothing to save, signature -----------------------------------------

def test_revision_never_repeats_across_documents():
    seen = [document.open_bytes(e01_pdfs.multi_page_pdf())["revision"]]
    _stamp()
    seen.append(document.info()["revision"])
    seen.append(document.undo()["revision"])
    seen.append(document.open_bytes(e01_pdfs.simple_pdf(), discard=True)["revision"])
    document.close()
    seen.append(document.open_bytes(e01_pdfs.simple_pdf())["revision"])
    assert len(set(seen)) == len(seen), seen


def test_unmodified_save_writes_nothing(tmp_path):
    path = _write(tmp_path, "plain.pdf", e01_pdfs.simple_pdf())
    before = os.stat(path).st_mtime_ns, open(path, "rb").read()
    document.open_path(path)
    with pytest.raises(document.DocumentError) as err:
        document.save()
    assert err.value.code == "nothing_to_save"
    with pytest.raises(document.DocumentError) as err:
        document.save(path)
    assert err.value.code == "nothing_to_save"
    assert (os.stat(path).st_mtime_ns, open(path, "rb").read()) == before
    _stamp()
    document.undo()
    with pytest.raises(document.DocumentError) as err:
        document.save()
    assert err.value.code == "nothing_to_save"


def test_signed_original_needs_the_confirmation_flag(tmp_path):
    original = e01_pdfs.signed_pdf()
    path = _write(tmp_path, "signed.pdf", original)
    document.open_path(path)
    with pytest.raises(document.DocumentError) as err:
        document.save()
    assert err.value.code == "nothing_to_save"
    _stamp()
    for call in (lambda: document.save(), lambda: document.save(path, overwrite=True)):
        with pytest.raises(document.DocumentError) as err:
            call()
        assert err.value.code == "would_invalidate_signature"
    assert open(path, "rb").read() == original
    # A copy elsewhere leaves the signed original as it is, without confirmation.
    copy = str(tmp_path / "copy.pdf")
    document.save(copy)
    assert open(path, "rb").read() == original
    _stamp("MORE")
    with pytest.raises(document.DocumentError) as err:
        document.save(path, overwrite=True)
    assert err.value.code == "would_invalidate_signature"
    document.save(path, overwrite=True, confirm_invalidate_signature=True)
    assert "MORE" in _text(path)
    # Asked once: the signature of the file is already gone.
    _stamp("AGAIN")
    document.save()
    assert "AGAIN" in _text(path)

"""Step 16, engine: « Enregistrer » keeps the protection of the PDF as it is (points 1 to 7).

« The three cases » of the recipe: (A) restrictions only, no opening password, owner password
unknown; (B) two distinct passwords, opened by the opening password alone; (C) the same file,
opened by the owner password alone. « The four methods »: RC4 40, RC4 128, AES 128, AES 256.
« The same protection »: on the file written, read back by PyMuPDF in a new process
(``reread``), the same /Encrypt entries and first /ID as the original, the same need of a
password, the opening password (none at case A) gives the same answer and rights, the owner
password gives bit 4, a wrong password is refused. The PDF are made here. This file is a
negative control of the step: without the work of step 16 it fails, it never skips.
"""

from __future__ import annotations

import contextlib
import json
import logging
import os
import re
import subprocess
import sys
from pathlib import Path

import pymupdf
import pytest

from app.engine import document

OPEN_PW = "Ouvre-16a"
OWNER_PW = "Droits-16b"
WRONG_PW = "pas-le-bon"
PERMISSIONS = pymupdf.PDF_PERM_PRINT | pymupdf.PDF_PERM_COPY
METHODS = {
    "rc4-40": pymupdf.PDF_ENCRYPT_RC4_40,
    "rc4-128": pymupdf.PDF_ENCRYPT_RC4_128,
    "aes-128": pymupdf.PDF_ENCRYPT_AES_128,
    "aes-256": pymupdf.PDF_ENCRYPT_AES_256,
}
# case: (opening password of the file, password the user gives at the opening)
CASES = {"A": ("", None), "B": (OPEN_PW, OPEN_PW), "C": (OPEN_PW, OWNER_PW)}
ENCRYPT_KEYS = ("Filter", "V", "R", "Length", "P", "O", "U", "OE", "UE", "Perms",
                "EncryptMetadata", "CF", "StmF", "StrF")
ADDED = "Ajout seize"


def protected_pdf(method: int, case: str) -> bytes:
    """Two pages of text, protected by ``method`` as ``case`` says."""
    doc = pymupdf.open()
    for n in range(2):
        doc.new_page(width=595, height=842).insert_text(
            (72, 100), f"Page {n + 1} du contrat", fontsize=14, fontname="helv")
    data = doc.tobytes(encryption=method, user_pw=CASES[case][0], owner_pw=OWNER_PW,
                       permissions=PERMISSIONS)
    doc.close()
    return data


def write(tmp_path, data: bytes, name: str) -> Path:
    path = tmp_path / name
    path.write_bytes(data)
    return path


def open_case(tmp_path, method: int, case: str, name: str = "contrat.pdf") -> Path:
    path = write(tmp_path, protected_pdf(method, case), name)
    (tmp_path / "ref").mkdir(exist_ok=True)
    write(tmp_path / "ref", path.read_bytes(), "original.pdf")
    document.open_path(str(path), password=CASES[case][1])
    return path


def reference(tmp_path) -> Path:
    """A copy of the original file, never written by the engine."""
    return tmp_path / "ref" / "original.pdf"


def modify() -> None:
    """A rotation of a page and a text added, two operations of the undo history."""
    document.apply("rotate", lambda d: d[0].set_rotation(90), label="Rotation")
    document.apply("text", lambda d: d[1].insert_text((72, 300), ADDED, fontsize=12,
                                                     fontname="helv"), label="Texte")


def refused(code: str, fn, *args, **kwargs) -> document.DocumentError:
    with pytest.raises(document.DocumentError) as err:
        fn(*args, **kwargs)
    assert err.value.code == code, (err.value.code, err.value.detail)
    return err.value


def leftovers(folder: Path) -> list[str]:
    return sorted(p.name for p in folder.iterdir() if p.name.startswith(".~"))


# ---- read back in a new process -----------------------------------------------------------

_REREAD = r"""
import json, re, sys
for p in sys.path:
    import os
    if os.path.isdir(os.path.join(p, "pymupdf")) and hasattr(os, "add_dll_directory"):
        os.add_dll_directory(os.path.join(p, "pymupdf"))
import pymupdf
KEYS = json.loads(sys.argv[1])
jobs = json.loads(sys.argv[2])

def printed(d, kind, value):
    if kind == "xref":
        return d.xref_object(int(value.split()[0]), compressed=True)
    return value

out = []
for path, passwords in jobs:
    item = {"tries": {}}
    with pymupdf.open(path) as d:
        kind, value = d.xref_get_key(-1, "Encrypt")
        item["encrypt"] = None if kind == "null" else printed(d, kind, value)
        item["keys"] = {k: list(d.xref_get_key(-1, "Encrypt/" + k)) for k in KEYS}
        kind, value = d.xref_get_key(-1, "ID")
        ids = re.findall(r"<[0-9A-Fa-f]*>|\((?:\\.|[^\\)])*\)", printed(d, kind, value) or "")
        item["id"] = ids
        item["needs_pass"] = bool(d.needs_pass)   # read before any authenticate
        item["permissions"] = d.permissions
        item["method"] = (d.metadata or {}).get("encryption") if not d.needs_pass else None
    for pw in passwords:
        with pymupdf.open(path) as d:
            rc = d.authenticate(pw)
            item["tries"][pw] = [rc, d.permissions]
            if rc and "texts" not in item:
                item["texts"] = [p.get_text() for p in d]
                item["rotation"] = d[0].rotation
                item["keywords"] = (d.metadata or {}).get("keywords")
                item["method"] = (d.metadata or {}).get("encryption")
    if "texts" not in item:
        with pymupdf.open(path) as d:
            if not d.needs_pass:
                item["texts"] = [p.get_text() for p in d]
                item["rotation"] = d[0].rotation
                item["keywords"] = (d.metadata or {}).get("keywords")
    out.append(item)
print(json.dumps(out))
"""


def _python() -> str:
    """The Python of the project .venv (the first one above this file), else this one."""
    here = Path(__file__).resolve()
    for folder in here.parents:
        candidate = folder / ".venv" / "Scripts" / "python.exe"
        if candidate.is_file():
            return str(candidate)
    return sys.executable


def reread(*paths, passwords=(OPEN_PW, OWNER_PW, WRONG_PW)) -> list[dict]:
    """Read back each file in one new process (the sys.path of the conftest given to it)."""
    jobs = [[str(Path(p).resolve()), list(passwords)] for p in paths]
    env = dict(os.environ, PYTHONPATH=os.pathsep.join(sys.path))
    run = subprocess.run([_python(), "-c", _REREAD, json.dumps(ENCRYPT_KEYS), json.dumps(jobs)],
                         capture_output=True, text=True, encoding="utf-8", timeout=180, env=env)
    assert run.returncode == 0, run.stderr
    return json.loads(run.stdout.strip().splitlines()[-1])


def assert_same_protection(original: dict, written: dict, case: str) -> None:
    """The definition of « the same protection » of the recipe (head)."""
    assert original["encrypt"] is not None
    assert written["encrypt"] == original["encrypt"]
    for key in ENCRYPT_KEYS:
        assert written["keys"][key] == original["keys"][key], key
    assert written["id"][0] == original["id"][0]
    assert written["needs_pass"] == original["needs_pass"] == (case != "A")
    assert written["permissions"] == original["permissions"]
    for pw in (OPEN_PW, OWNER_PW, WRONG_PW):
        assert written["tries"][pw] == original["tries"][pw], pw
    assert written["tries"][OWNER_PW][0] & 4
    if case != "A":
        assert written["tries"][OPEN_PW][0] & 2 and not written["tries"][OPEN_PW][0] & 4
        assert written["tries"][WRONG_PW][0] == 0
    assert written["method"] == original["method"]


# ---- point 1: the three cases by the four methods --------------------------------------------

@pytest.mark.parametrize("method", list(METHODS), ids=list(METHODS))
@pytest.mark.parametrize("case", list(CASES))
def test_save_and_save_as_keep_the_protection(tmp_path, case, method):
    path = open_case(tmp_path, METHODS[method], case)
    modify()
    document.save()  # « Enregistrer », into the file of origin
    other = tmp_path / "copie.pdf"
    document.save(str(other))  # « Enregistrer sous »
    original, saved, saved_as = reread(reference(tmp_path), path, other)
    for written in (saved, saved_as):
        assert_same_protection(original, written, case)
        assert written["rotation"] == 90 and ADDED in written["texts"][1]
        assert "Page 1 du contrat" in written["texts"][0]
    # the open document keeps the state of protection the opening read
    info = document.info()
    assert not info["modified"] and info["path"] == str(other)
    assert info["unknown_owner"] == (case == "A") and info["encrypted"] == (case != "A")


@pytest.mark.parametrize("case", list(CASES))
def test_no_password_drawn_nor_swapped(tmp_path, case):
    """B11 (owner password drawn at random) and B15 (opening password replaced by the owner
    one): the /O and /U of the file written are those of the original, octet for octet."""
    path = open_case(tmp_path, METHODS["aes-256"], case)
    modify()
    document.save()
    with pymupdf.open(str(reference(tmp_path))) as a, pymupdf.open(str(path)) as b:
        for key in ("O", "U", "OE", "UE", "Perms"):
            assert a.xref_get_key(-1, f"Encrypt/{key}") == b.xref_get_key(-1, f"Encrypt/{key}")
    reopened = reread(path)[0]
    if case == "C":  # the opening password still opens it, with its own rights only
        assert reopened["tries"][OPEN_PW] == [2, reread(reference(tmp_path))[0]["tries"][OPEN_PW][1]]


# ---- point 2: through the history, hooks run on the working copy ---------------------------

@pytest.mark.parametrize("method", ["rc4-40", "aes-256"])
@pytest.mark.parametrize("case", list(CASES))
def test_protection_kept_through_undo_redo_failure_and_hooks(tmp_path, case, method):
    path = open_case(tmp_path, METHODS[method], case)
    with document.locked() as doc:
        rights = (doc.permissions, doc.metadata["encryption"])
    seen = []

    def hook(work):
        seen.append(work.metadata.get("encryption"))
        work.set_metadata({**work.metadata, "keywords": "crochet-16"})

    unregister = document.before_save(hook)
    try:
        modify()
        for step in (document.undo, document.redo, document.undo, document.redo):
            step()
            with document.locked() as doc:
                assert (doc.permissions, doc.metadata["encryption"]) == rights

        def broken(d):
            d.new_page()
            raise RuntimeError("fake failure")

        with pytest.raises(document.OperationFailed):
            document.apply("broken", broken)
        with document.locked() as doc:
            assert (doc.permissions, doc.metadata["encryption"]) == rights
            assert doc.page_count == 2
        document.save()
    finally:
        unregister()
    assert seen == [rights[1]]  # the hook ran once, on a copy that is still protected
    with document.locked() as doc:  # never on the open document
        assert doc.metadata.get("keywords") != "crochet-16"
    original, written = reread(reference(tmp_path), path)
    assert_same_protection(original, written, case)
    assert written["keywords"] == "crochet-16"
    assert written["rotation"] == 90 and ADDED in written["texts"][1]


# ---- point 3: restrictions only, no refusal, nothing removed ----------------------------------

@pytest.mark.parametrize("confirm", [False, True])
def test_restrictions_only_saved_without_question_and_kept(tmp_path, confirm):
    path = open_case(tmp_path, METHODS["aes-128"], "A")
    assert document.info()["unknown_owner"]
    modify()
    document.save(confirm_unprotect=confirm)  # never would_remove_protection
    document.apply("again", lambda d: d[0].insert_text((72, 400), "Encore", fontsize=12))
    document.save(str(tmp_path / "sous.pdf"), confirm_unprotect=confirm)
    original, saved, saved_as = reread(reference(tmp_path), path, tmp_path / "sous.pdf")
    for written in (saved, saved_as):
        assert_same_protection(original, written, "A")
    assert "Encore" in saved_as["texts"][0]
    assert document.info()["unknown_owner"]


def test_would_remove_protection_no_longer_raised_by_save():
    source = Path(document.__file__).read_text(encoding="utf-8")
    body = source[source.index("def save("):]
    assert "would_remove_protection" not in body.split('"""', 2)[2]


# ---- point 4: a declared protection is written as declared -----------------------------------

def test_declared_protection_written_as_declared(tmp_path):
    plain = pymupdf.open()
    plain.new_page().insert_text((72, 100), "Libre", fontsize=14)
    path = write(tmp_path, plain.tobytes(), "libre.pdf")
    document.open_path(str(path))
    document.declare_encryption("Neuf-ouvre", "Neuf-droits", PERMISSIONS)
    assert not document.info()["unknown_owner"] and document._s.encryption["declared"]
    modify_page = lambda d: d[0].insert_text((72, 300), ADDED, fontsize=12)  # noqa: E731
    document.apply("text", modify_page)
    document.save()
    written = reread(path, passwords=("Neuf-ouvre", "Neuf-droits", WRONG_PW))[0]
    assert written["needs_pass"]
    assert written["tries"]["Neuf-ouvre"][0] == 2 and written["tries"]["Neuf-droits"][0] & 4
    assert written["tries"][WRONG_PW][0] == 0
    assert written["tries"]["Neuf-ouvre"][1] & 0xF3C == PERMISSIONS
    assert "256-bit AES" in written["method"] and ADDED in written["texts"][0]


# ---- point 5: refuse rather than change ------------------------------------------------------

def _plain_writer(work, tmp, options):
    work.save(tmp, garbage=1, deflate=True, encryption=pymupdf.PDF_ENCRYPT_NONE)


def _random_owner_writer(work, tmp, options):
    """The defect B11: the same opening password, the owner one drawn at random."""
    work.save(tmp, garbage=1, deflate=True, encryption=pymupdf.PDF_ENCRYPT_AES_256,
              user_pw=OPEN_PW, owner_pw="tire-au-hasard", permissions=PERMISSIONS)


@pytest.mark.parametrize("writer", [_plain_writer, _random_owner_writer], ids=["plain", "random"])
@pytest.mark.parametrize("case", list(CASES))
def test_writer_losing_the_protection_is_refused(tmp_path, monkeypatch, case, writer):
    path = open_case(tmp_path, METHODS["aes-256"], case)
    modify()
    before = path.read_bytes()
    monkeypatch.setattr(document, "_write", writer)
    for target in (None, str(tmp_path / "autre.pdf")):
        err = refused("protection_not_kept", document.save, target)
        assert err.status == 409
        assert path.read_bytes() == before and not (tmp_path / "autre.pdf").exists()
        assert leftovers(tmp_path) == []
        assert document.info()["modified"] and document.info()["path"] == str(path)
    monkeypatch.undo()  # the real writer: the same save then goes through
    document.save()
    assert_same_protection(*reread(reference(tmp_path), path), case)


def test_declared_protection_lost_by_the_writer_is_refused(tmp_path, monkeypatch):
    path = write(tmp_path, protected_pdf(METHODS["aes-256"], "B"), "d.pdf")
    document.open_path(str(path), password=OPEN_PW)
    document.declare_encryption(OPEN_PW, OWNER_PW, PERMISSIONS)
    modify()
    before = path.read_bytes()
    monkeypatch.setattr(document, "_write", _plain_writer)
    refused("protection_not_kept", document.save)
    assert path.read_bytes() == before and leftovers(tmp_path) == []


def test_plain_pdf_that_gains_a_protection_is_refused(tmp_path, monkeypatch):
    plain = pymupdf.open()
    plain.new_page().insert_text((72, 100), "Libre", fontsize=14)
    path = write(tmp_path, plain.tobytes(), "libre.pdf")
    document.open_path(str(path))
    document.apply("text", lambda d: d[0].insert_text((72, 300), ADDED, fontsize=12))
    before = path.read_bytes()
    monkeypatch.setattr(document, "_write", _random_owner_writer)
    refused("protection_not_kept", document.save)
    assert path.read_bytes() == before and leftovers(tmp_path) == []
    monkeypatch.undo()
    document.save()
    with pymupdf.open(str(path)) as doc:
        assert not doc.needs_pass and doc.metadata["encryption"] is None


# ---- point 6: temporary file then replacement ------------------------------------------------

def _failing_writer(work, tmp, options):
    with open(tmp, "wb") as fh:
        fh.write(b"%PDF-1.7 half written")
    raise OSError("disk full (fake)")


@pytest.mark.parametrize("where", ["write", "replace"])
@pytest.mark.parametrize("case", list(CASES))
def test_failure_leaves_the_original_intact(tmp_path, monkeypatch, case, where):
    path = open_case(tmp_path, METHODS["rc4-128"], case)
    modify()
    before = path.read_bytes()
    if where == "write":
        monkeypatch.setattr(document, "_write", _failing_writer)
    else:
        def no_replace(src, dst):
            raise PermissionError("held by another program (fake)")
        monkeypatch.setattr(document.os, "replace", no_replace)
    refused("save_failed", document.save)
    assert path.read_bytes() == before and leftovers(tmp_path) == []
    assert document.info()["modified"]


# ---- point 7: no cracking, no leak -----------------------------------------------------------

def _spy_authenticate(monkeypatch) -> list:
    calls = []
    real = pymupdf.Document.authenticate

    def spy(self, password):
        calls.append(password)
        return real(self, password)

    monkeypatch.setattr(pymupdf.Document, "authenticate", spy)
    return calls


@pytest.mark.parametrize("case", list(CASES))
def test_only_the_given_password_is_ever_tried(tmp_path, monkeypatch, case):
    calls = _spy_authenticate(monkeypatch)
    open_case(tmp_path, METHODS["aes-256"], case)
    modify()
    document.undo()
    document.redo()
    with pytest.raises(document.OperationFailed):
        document.apply("broken", lambda d: 1 / 0)
    document.save()
    document.save(str(tmp_path / "sous.pdf"))
    given = CASES[case][1]
    assert set(calls) <= ({given} if given else set())
    if given:
        assert calls  # the snapshots are read with it


def test_unknown_opening_password_never_opens(tmp_path, monkeypatch):
    path = write(tmp_path, protected_pdf(METHODS["aes-256"], "B"), "ferme.pdf")
    calls = _spy_authenticate(monkeypatch)
    refused("password_required", document.open_path, str(path))
    refused("wrong_password", document.open_path, str(path), password=WRONG_PW)
    assert calls == [WRONG_PW] and not document.info()["open"]


def test_no_key_computed_outside_pymupdf():
    source = Path(document.__file__).read_text(encoding="utf-8")
    assert not re.search(r"^\s*(import|from)\s+(hashlib|hmac|Crypto|Cryptodome|cryptography)\b",
                         source, re.M)
    assert not re.search(r"\bopen\([^)]*(dict|words|passwords)[^)]*\.txt", source)


def _held(value, secret: str) -> bool:
    """Whether ``secret`` sits in ``value`` (strings, containers, bytes)."""
    if isinstance(value, str):
        return secret in value
    if isinstance(value, (bytes, bytearray)):
        return secret.encode() in value
    if isinstance(value, dict):
        return any(_held(k, secret) or _held(v, secret) for k, v in value.items())
    if isinstance(value, (list, tuple, set)):
        return any(_held(v, secret) for v in value)
    return False


@pytest.mark.parametrize("case", ["B", "C"])
def test_password_in_no_reply_error_nor_log_and_forgotten(tmp_path, monkeypatch, caplog, case):
    caplog.set_level(logging.DEBUG)
    secret = CASES[case][1]
    path = open_case(tmp_path, METHODS["aes-256"], case)
    replies = [document.info()]
    modify()
    replies += [document.undo(), document.redo()]
    errors = []
    with pytest.raises(document.OperationFailed) as err:
        document.apply("broken", lambda d: 1 / 0)
    errors.append(err.value)
    with monkeypatch.context() as m:
        m.setattr(document, "_write", _plain_writer)
        errors.append(refused("protection_not_kept", document.save))
    with monkeypatch.context() as m:
        m.setattr(document, "_write", _failing_writer)
        errors.append(refused("save_failed", document.save))
    replies.append(document.save())
    errors.append(refused("wrong_password", document.open_path, str(path), password=WRONG_PW,
                          discard=True))
    for reply in replies:
        assert not _held(json.dumps(reply), secret)
    for e in errors:
        assert not _held([str(e), e.detail, repr(e.extra), repr(e.args)], secret)
    assert secret not in caplog.text
    assert document._s.password == secret  # in memory, while the document is open
    # forgotten at the opening of another document, and at the closing
    other = write(tmp_path, protected_pdf(METHODS["aes-256"], "A"), "autre.pdf")
    document.open_path(str(other))
    assert not _held(list(vars(document._s).values()), secret)
    document.open_path(str(path), password=secret)
    document.close()
    assert not _held(list(vars(document._s).values()), secret)


def test_case_a_holds_no_password(tmp_path):
    open_case(tmp_path, METHODS["aes-256"], "A")
    assert document._s.password is None and document._s.encryption is None

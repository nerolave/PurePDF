"""Step 92, the index and the work of the window (recette 92, points 1, 2, 5, 6 and 7)."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import pymupdf
import pytest

from app.engine import biffage, biffage_copie, biffage_travail as travail, document, index_biffage as index, partage
from app.engine import annoter, word
from app.engine.document import DocumentError
from fixtures import e05_pdfs, e92_pdfs as pdfs

SECRET = "Mot de passe 92 !"
pytestmark = pytest.mark.skipif(e05_pdfs.tessdata_dir() is None, reason="no tessdata")


@pytest.fixture(autouse=True)
def place(tmp_path, monkeypatch):
    """The preferences and the copies of this test, never those of the user."""
    monkeypatch.setenv("EDITEUR_PDF_PREFERENCES", str(tmp_path / "prefs" / "preferences.json"))
    monkeypatch.setenv("EDITEUR_PDF_TESSDATA", str(e05_pdfs.tessdata_dir()))
    monkeypatch.setattr(partage, "_base", lambda: str(tmp_path / "PurePDF-partage"))
    monkeypatch.setattr(partage, "_home", None)
    # the child is exercised by test_the_whole_way_in_a_child alone; here the same work, in this process
    monkeypatch.setattr(word, "run", lambda work, args, step, said: work(lambda *told: step(*told), *args))
    yield tmp_path
    travail.forget()
    if partage._held:
        partage._held.close()


def refused(code: str, call, *args, **kwargs) -> DocumentError:
    with pytest.raises(DocumentError) as error:
        call(*args, **kwargs)
    assert error.value.code == code
    return error.value


def opened(tmp_path: Path, data: bytes, name: str = "Relevé de Claire Vernolle 14328.pdf") -> int:
    path = tmp_path / name
    path.write_bytes(data)
    document.open_path(str(path))
    return document._s.revision


ENTRY = {"family": "word", "genre": "nom", "key": "vernolle", "value": "vernolle", "out": "Modèle"}
VALUE = {"genre": "nom", "key": "claire vernolle", "value": "Claire VERNOLLE", "out": "Anne MODÈLE"}


# ---- the index --------------------------------------------------------------------------------

def test_an_index_is_created_written_read_renamed_and_erased():
    assert index.listed() == []
    one = index.create("  Dossier   Exemple ")
    one.entries, one.values = [ENTRY], [VALUE]
    index.save(one)
    again = index.read(one.ident)
    assert (again.name, again.entries, again.values, again.turn) == ("Dossier Exemple", [ENTRY], [VALUE], 2)
    index.create("Autre")
    assert [i["name"] for i in index.listed()] == ["Autre", "Dossier Exemple"]     # the last used first
    refused("biffage_index_exists", index.create, "dossier exemple")
    refused("biffage_index_exists", index.rename, one.ident, "AUTRE")
    assert index.rename(one.ident, "Dossier Essai") == "Dossier Essai"
    assert index.read(one.ident).values == [VALUE]
    index.delete(one.ident)
    assert [i["name"] for i in index.listed()] == ["Autre"]
    refused("biffage_index_missing", index.read, one.ident)


def test_the_file_says_nothing_without_the_session_not_even_its_name(tmp_path):
    one = index.create("Dossier Vernolle")
    one.entries, one.values = [ENTRY], [VALUE]
    index.save(one)
    files = [p for p in (tmp_path / "prefs").rglob("*") if p.is_file()]
    assert [p for p in files if p.suffix == ".index"] and not [p for p in files if p.suffix == ".tmp"]
    for path in files:
        assert "ernolle" not in str(path)
        raw = path.read_bytes()
        for text in ("ernolle", "ERNOLLE", "Modèle", "MODÈLE", "Dossier", "entries"):
            for code in ("utf-8", "utf-16-le"):
                assert text.encode(code) not in raw


@pytest.mark.skipif(sys.platform != "win32", reason="the protection of Windows")
def test_the_protection_is_the_one_of_windows_for_this_user():
    """Undone by .NET with the same entropy: a true DPAPI blob, of the scope of the user."""
    raw = index._protected(b"essai 92")
    assert b"essai" not in raw
    script = ("Add-Type -AssemblyName System.Security;"
              f"$b=[Convert]::FromHexString('{raw.hex()}');$e=[Convert]::FromHexString('{index.MAGIC.hex()}');"
              "[Text.Encoding]::UTF8.GetString([Security.Cryptography.ProtectedData]::Unprotect($b,$e,'CurrentUser'))")
    done = subprocess.run(["pwsh", "-NoProfile", "-Command", script], capture_output=True, text=True, timeout=60)
    if done.returncode:
        pytest.skip("no PowerShell 7 here")
    assert done.stdout.strip() == "essai 92"
    with pytest.raises(OSError):
        index._unprotected(raw[:-3] + b"abc")


def test_a_password_seals_the_content_and_not_the_name():
    one = index.create("Dossier Exemple", SECRET)
    one.entries, one.values = [ENTRY], [VALUE]
    index.save(one)
    assert index.listed() == [{"id": one.ident, "name": "Dossier Exemple", "locked": True, "readable": True}]
    refused("biffage_index_locked", index.read, one.ident)
    wrong = refused("biffage_index_wrong_password", index.read, one.ident, "autre mot de passe")
    assert "autre" not in str(wrong)
    assert index.read(one.ident, SECRET).values == [VALUE]
    clear = index._unprotected((index.folder() / f"{one.ident}.index").read_bytes()[len(index.MAGIC):])
    assert b"ernolle" not in clear and SECRET.encode() not in clear       # what the session alone gives
    index.rename(one.ident, "Autre nom")                                  # without the password
    assert index.read(one.ident, SECRET).entries == [ENTRY]
    refused("annoter_password_short", index.create, "Court", "abc")


def test_two_windows_do_not_lose_each_other_s_replacements():
    one = index.create("Dossier")
    other = index.read(one.ident)
    index.save(other)
    one.entries = [ENTRY]
    refused("biffage_index_changed", index.save, one)
    assert index.read(one.ident).entries == []


def test_a_damaged_or_later_index_is_told_and_kept():
    one = index.create("Dossier")
    path = index.folder() / f"{one.ident}.index"
    envelope = json.loads(index._unprotected(path.read_bytes()[len(index.MAGIC):]))
    assert envelope["format"] == 1 and set(envelope) == {"format", "id", "name", "created", "used", "turn", "content"}
    path.write_bytes(index.MAGIC + index._protected(json.dumps({**envelope, "format": 2}).encode()))
    before = path.read_bytes()
    for call in (lambda: index.read(one.ident), lambda: index.save(one), lambda: index.rename(one.ident, "x")):
        refused("biffage_index_newer", call)
    assert path.read_bytes() == before
    path.write_bytes(b"\0" * 40)
    refused("biffage_index_unreadable", index.read, one.ident)
    assert index.listed() == [{"id": one.ident, "name": "", "locked": False, "readable": False}]


@pytest.mark.parametrize("ident", ["../preferences", "0" * 15, "", None, "0" * 16 + "\n", "ABCDEF0123456789"])
def test_an_id_never_leads_out_of_the_folder(ident):
    refused("biffage_index_missing", index.delete, ident)


@pytest.mark.parametrize("name", ["", "  ", "x" * 81, "a\u202eb", None, 3])
def test_a_name_of_index_is_one_plain_line(name):
    refused("biffage_index_name", index.create, name)


# ---- the work of the window -------------------------------------------------------------------

def _start(tmp_path, chosen=None, **extra) -> str:
    return travail.search(opened(tmp_path, pdfs.statement(**extra)), chosen)["work"]


def test_the_rows_their_counts_and_the_kinds(tmp_path):
    work = _start(tmp_path)
    refused("biffage_gone", travail.rows, work)            # no replacement chosen yet
    rows = travail.choose(work)["rows"]
    by = {r["value"]: r for r in rows}
    assert by[pdfs.NAME]["kind"] == "nom" and by[pdfs.NAME]["count"] == 4
    assert by["14328"]["count"] == 2                       # alone; the one of the RIB is of the RIB
    assert by["1 250,75"]["kind"] == "montant"
    assert [r["what"] for r in rows if r["kind"] == "image"] == ["image"]
    assert all(r["count"] for r in rows) and len({r["id"] for r in rows}) == len(rows)
    outs = [r["out"] for r in rows if r["out"]]
    assert len(set(outs)) == len(outs)


def test_the_same_index_gives_the_same_replacements_to_another_document(tmp_path):
    one = index.create("Dossier Exemple")
    work = _start(tmp_path)
    rows = travail.choose(work, one.ident)["rows"]
    ticked = [r["id"] for r in rows if r["kind"] != "montant"]
    travail.make(work, ticked)
    kept = index.read(one.ident)
    assert {v["value"] for v in kept.values} >= {pdfs.NAME, "14328", pdfs.IBAN}
    assert not [e for e in kept.entries if e["family"] == "amount"]       # only what was ticked
    first = {r["value"]: r["out"] for r in rows}

    with pymupdf.open() as doc:
        page = doc.new_page()
        page.insert_text((40, 60), "Courrier pour Vernolle, référence 14328, reste à voir")
        page.insert_text((40, 80), "Mme Zoé QUERBOIS")
        other = doc.tobytes()
    got = travail.search(opened(tmp_path, other, "autre.pdf"))
    assert got["suggested"] == one.ident                  # its values are here
    rows = travail.choose(got["work"], one.ident)["rows"]
    again = {r["value"]: r["out"] for r in rows}
    assert again[pdfs.NAME] == first[pdfs.NAME] and again["14328"] == first["14328"]
    assert again["Mme Zoé QUERBOIS"] not in first.values()
    data, _report = travail.make(got["work"], [r["id"] for r in rows])
    text = pymupdf.open(stream=data)[0].get_text()
    assert first["14328"] in text and "ernolle" not in text


def test_at_random_nothing_is_kept_and_nothing_repeats(tmp_path):
    work = _start(tmp_path)
    rows = travail.choose(work)["rows"]
    assert travail.choose(work)["rows"] == rows           # the same as long as the window is open
    travail.make(work, [r["id"] for r in rows if r["kind"] == "compte"])
    assert not (tmp_path / "prefs").exists() or not list((tmp_path / "prefs").rglob("*.index"))
    travail.forget()
    refused("biffage_gone", travail.rows, work)
    other = travail.choose(travail.search(document._s.revision)["work"])["rows"]
    accounts = lambda some: {r["out"] for r in some if r["genre"] == "compte"}  # noqa: E731
    assert not accounts(rows) & accounts(other)


def test_a_value_added_by_hand_and_its_replacement_typed(tmp_path):
    work = _start(tmp_path)
    travail.choose(work)
    refused("biffage_value_absent", travail.add, work, "Tartempion")
    refused("biffage_bad_value", travail.add, work, "  ")
    got = travail.add(work, "Fonds Monde")                # words the document uses: only side by side
    row = next(r for r in got["rows"] if r["id"] == got["row"])
    assert row["count"] == 1 and row["out"] != "Fonds Monde"
    refused("biffage_replacement_is_real", travail.retype, work, row["id"], "12 rue des Lilas")
    rows = travail.retype(work, row["id"], "Support Alpha")["rows"]
    assert next(r["out"] for r in rows if r["id"] == row["id"]) == "Support Alpha"
    data, _report = travail.make(work, [row["id"]])
    text = pdfs.everything(data)
    assert "Support Alpha" in text and "Fonds Monde" not in text and "Fonds Europe" in text
    assert "VERNOLLE" in text                             # what is not ticked stays


def test_the_original_never_changes_and_the_copy_is_named_without_a_value(tmp_path):
    revision = opened(tmp_path, pdfs.statement())
    path = Path(document._s.path)
    before, modified = path.read_bytes(), document.is_modified()
    work = travail.search(revision)["work"]
    rows = travail.choose(work)["rows"]
    ticked = [r["id"] for r in rows if r["kind"] != "montant"]
    name = travail.proposed_name(work, ticked)["name"]
    assert name.endswith(" biffé.pdf") and "ernolle" not in name and "14328" not in name and "Claire" not in name
    refused("is_current_document", travail.save, work, ticked, str(path), True)
    made = travail.save(work, ticked, str(tmp_path / name))
    assert pdfs.left((tmp_path / name).read_bytes()) == [] and made["name"] == name
    refused("file_exists", travail.save, work, ticked, str(tmp_path / name))
    assert path.read_bytes() == before and document.is_modified() == modified and document._s.revision == revision


@pytest.mark.parametrize("stem", ["releve_VERNOLLE_14328", "xvernollex2024", "FR4830004000010000001432845"])
def test_a_name_of_file_never_keeps_a_value(tmp_path, stem):
    work = travail.search(opened(tmp_path, pdfs.statement(), stem + ".pdf"))["work"]
    rows = travail.choose(work)["rows"]
    name = travail.proposed_name(work, [r["id"] for r in rows])["name"].lower()
    assert "vernolle" not in name and "14328" not in name


def test_a_copy_refused_says_the_row_and_writes_nothing(tmp_path, monkeypatch):
    one = index.create("Dossier")
    work = _start(tmp_path)
    rows = travail.choose(work, one.ident)["rows"]

    def same(page, *_a):
        return pymupdf.open(stream=getattr(page, "parent", page).tobytes(), filetype="pdf")

    monkeypatch.setattr(biffage_copie, "text_page", same)
    monkeypatch.setattr(biffage_copie, "image_page", same)
    name = next(r for r in rows if r["value"] == pdfs.NAME)
    error = refused("biffage_leak", travail.save, work, [name["id"]], str(tmp_path / "copie.pdf"))
    assert error.extra["row"] == name["id"] and error.extra["page"] == 0
    assert "ernolle" not in str(error) + repr(error.extra)
    assert not (tmp_path / "copie.pdf").exists() and index.read(one.ident).entries == []


def test_an_index_that_cannot_be_written_gives_no_copy(tmp_path, monkeypatch):
    one = index.create("Dossier")
    work = _start(tmp_path)
    rows = travail.choose(work, one.ident)["rows"]
    index.save(index.read(one.ident))                     # another window
    refused("biffage_index_changed", travail.save, work, [rows[0]["id"]], str(tmp_path / "copie.pdf"))
    assert not (tmp_path / "copie.pdf").exists()


def test_a_replacement_of_the_index_that_is_a_name_here_is_refused_by_its_row(tmp_path):
    one = index.create("Dossier")
    one.entries = [{**ENTRY, "out": "Querbois"}]
    one.values = [{**VALUE, "out": "Anne QUERBOIS"}]
    index.save(one)
    with pymupdf.open() as doc:
        doc.new_page().insert_text((40, 60), "Mme Zoé QUERBOIS et Mme Claire VERNOLLE")
        data = doc.tobytes()
    work = travail.search(opened(tmp_path, data, "a.pdf"))["work"]
    rows = travail.choose(work, one.ident)["rows"]
    error = refused("biffage_replacement_is_real", travail.make, work, [r["id"] for r in rows])
    assert error.extra["row"] in {r["id"] for r in rows}


def test_a_change_of_the_document_ends_the_work(tmp_path):
    work = _start(tmp_path)
    travail.choose(work)
    document.apply("rotate", lambda doc: doc[0].set_rotation(90))
    refused("stale_revision", travail.rows, work)


def test_only_the_pages_chosen(tmp_path):
    work = _start(tmp_path, [1])
    rows = travail.choose(work)["rows"]
    assert not [r for r in rows if r["value"] == "Paul Durand"]           # of the first page
    data, report = travail.make(work, [r["id"] for r in rows])
    assert report["pages"] == 1 and pymupdf.open(stream=data).page_count == 1


def test_a_protected_document_asks_first(tmp_path):
    with pymupdf.open(stream=pdfs.statement(), filetype="pdf") as doc:
        data = doc.tobytes(encryption=pymupdf.PDF_ENCRYPT_AES_256, owner_pw="maitre 92", permissions=pymupdf.PDF_PERM_PRINT)
    revision = opened(tmp_path, data, "protege.pdf")
    refused("would_remove_protection", travail.search, revision)
    assert travail.search(revision, None, True)["work"]


def test_nothing_ticked_and_unknown_rows_are_refused(tmp_path):
    work = _start(tmp_path)
    travail.choose(work)
    refused("biffage_nothing", travail.make, work, [])
    refused("biffage_gone", travail.make, work, ["v999"])
    refused("biffage_gone", travail.make, "autre", ["v1"])


def test_the_whole_way_in_a_child_leaves_no_file_behind(tmp_path, monkeypatch):
    """The real chain: two child processes, the copy handed to the share; the temporary folder holds
    nothing else, and no temporary file ever says a value."""
    monkeypatch.undo()
    monkeypatch.setenv("EDITEUR_PDF_PREFERENCES", str(tmp_path / "prefs" / "preferences.json"))
    monkeypatch.setenv("EDITEUR_PDF_TESSDATA", str(e05_pdfs.tessdata_dir()))
    temp = tmp_path / "temp"
    temp.mkdir()
    for name in ("TMP", "TEMP", "TMPDIR"):
        monkeypatch.setenv(name, str(temp))
    monkeypatch.setattr(tempfile, "tempdir", None)
    monkeypatch.setattr(partage, "_home", None)
    one = index.create("Dossier")
    told = []
    monkeypatch.setattr(partage, "_step", lambda done, total, phase="": told.append(phase))
    work = travail.search(opened(tmp_path, pdfs.statement(everywhere=True)))["work"]
    rows = travail.choose(work, one.ident)["rows"]
    made = travail.share(work, [r["id"] for r in rows if r["kind"] != "montant"])
    assert pdfs.left(Path(made["path"]).read_bytes()) == []
    assert "ernolle" not in made["path"] and "14328" not in made["path"]
    files = [p for p in temp.rglob("*") if p.is_file()]
    assert sorted(p.name for p in files) == sorted([made["name"], partage.LOCK])
    assert {"biffage_lecture", "biffage_ecriture", "biffage_relecture"} <= set(told)


def test_a_failure_of_the_child_never_quotes_the_page(tmp_path, monkeypatch):
    def broken(*_a):
        raise word.ConversionFailed("Claire VERNOLLE 14328")

    monkeypatch.setattr(word, "run", broken)
    error = refused("biffage_failed", travail.search, opened(tmp_path, pdfs.statement()))
    assert "VERNOLLE" not in str(error) and error.__cause__ is None and error.__suppress_context__


def test_the_key_of_a_password_is_the_one_of_the_private_notes(monkeypatch):
    calls = []
    real = annoter._derive
    monkeypatch.setattr(annoter, "_derive", lambda *a: calls.append(1) or real(*a))
    one = index.create("Dossier", SECRET)
    index.read(one.ident, SECRET)
    assert len(calls) == 2
    assert re.fullmatch(r"[0-9a-f]{16}", one.ident) and os.path.isdir(index.folder())
    assert biffage.KINDS[0] == "nom"

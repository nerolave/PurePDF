"""Step 86, the copies of the menu « Partager » (app/engine/partage.py) and its routes, without any
page: recette 86, points 5 to 8. Windows is never called: its hand-over is replaced by a list."""

from __future__ import annotations

import io
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

import pymupdf
import pytest

from app import partage_windows
from app.engine import document, partage, recherche
from app.engine.document import DocumentError
from fixtures import e43_pdfs, e74_pdfs

SECRET = "Mot de passe 86!"


@pytest.fixture(autouse=True)
def base(tmp_path, monkeypatch):
    """The folder of the copies of this test, never the one of the user."""
    folder = tmp_path / "PurePDF-partage"
    monkeypatch.setattr(partage, "_base", lambda: str(folder))
    monkeypatch.setattr(partage, "_home", None)
    yield folder
    if partage._held:
        partage._held.close()


def _pdf(pages: int = 3, picture: bool = False) -> bytes:
    with pymupdf.open() as doc:
        for n in range(pages):
            page = doc.new_page()
            page.insert_text((60, 80), f"contrat page {n + 1}", fontsize=14)
        if picture:
            pix = pymupdf.Pixmap(pymupdf.csRGB, (0, 0, 1600, 1600), False)
            pix.set_rect(pix.irect, (180, 200, 220))
            noise = bytearray(pix.samples)
            noise[::7] = os.urandom(len(noise[::7]))
            pix = pymupdf.Pixmap(pymupdf.csRGB, 1600, 1600, bytes(noise), False)
            doc[0].insert_image((60, 120, 260, 320), pixmap=pix)
        return doc.tobytes()


@pytest.fixture
def saved(tmp_path):
    path = tmp_path / "Contrat été.pdf"
    path.write_bytes(_pdf())
    document.open_path(str(path))
    return path


def _turn():
    document.apply("turn", lambda doc: doc[0].set_rotation(90))


def _code(call, *args, **kwargs) -> str:
    with pytest.raises(DocumentError) as caught:
        call(*args, **kwargs)
    return caught.value.code


# ---- the copy ----------------------------------------------------------------------------------

def test_the_copy_holds_the_changes_in_progress_and_the_original_stays(saved, base):
    before = saved.read_bytes()
    _turn()
    made = partage.prepare("copier")
    assert made["name"] == "Contrat été.pdf" and made["path"] != str(saved)
    assert Path(made["path"]).is_relative_to(base)
    with pymupdf.open(made["path"]) as copy:
        assert copy.page_count == 3 and copy[0].rotation == 90
    assert saved.read_bytes() == before and document.is_modified()
    # the share pane is given the folder: nothing else may stand in it
    assert os.listdir(os.path.dirname(made["path"])) == [made["name"]]


def test_an_untouched_document_is_shared_as_its_own_bytes(saved):
    made = partage.prepare("application")
    assert Path(made["path"]).read_bytes() == saved.read_bytes()


def test_the_pages_chosen_only(saved):
    made = partage.prepare("mail", chosen=[2, 1])
    with pymupdf.open(made["path"]) as copy:
        assert [p.get_text().strip() for p in copy] == ["contrat page 2", "contrat page 3"]
    assert _code(partage.prepare, "mail", chosen=[7]) == "bad_pages"
    assert _code(partage.prepare, "mail", chosen=[]) == "bad_pages"
    assert _code(partage.prepare, "mail", revision=document._s.revision + 1) == "stale_revision"


def test_the_light_copy_weighs_less_and_reads_the_same():
    data = _pdf(2, picture=True)
    document.open_bytes(data, "photo.pdf")
    made = partage.prepare("copier", copy="allegee")
    assert made["lighter"] and made["size"] < made["size_before"] / 2
    with pymupdf.open(made["path"]) as copy:
        assert copy.page_count == 2 and "contrat page 2" in copy[1].get_text()
        assert max(copy[0].get_images()[0][2:4]) < 600


def test_a_document_that_cannot_be_lighter_is_shared_as_it_is(saved):
    made = partage.prepare("copier", copy="allegee")
    if not made["lighter"]:
        assert Path(made["path"]).read_bytes() == saved.read_bytes()
    assert made["size"] <= made["size_before"]


def test_a_child_that_fails_gives_the_copy_as_it_is(saved, monkeypatch):
    def broken(*args, **kwargs):
        raise RuntimeError("x")

    monkeypatch.setattr(partage.selection, "_apart", broken)
    made = partage.prepare("copier", copy="allegee")
    assert made["lighter"] is False and Path(made["path"]).read_bytes() == saved.read_bytes()


def test_the_protected_copy_asks_its_password_and_leaves_it_nowhere(saved, base):
    before = saved.read_bytes()
    made = partage.prepare("copier", chosen=[0, 1], copy="protegee", password=SECRET, confirmation=SECRET)
    with pymupdf.open(made["path"]) as copy:
        assert copy.needs_pass and not copy.authenticate("autre")
        assert copy.authenticate(SECRET) and copy.page_count == 2
        assert "AES" in copy.metadata["encryption"]
    for path in base.rglob("*"):
        if path.is_file() and path.name != partage.LOCK:
            assert SECRET.encode() not in path.read_bytes()
            assert b"contrat page" not in path.read_bytes()
    assert SECRET not in json.dumps(made)
    assert saved.read_bytes() == before
    # the document open is not protected for all that
    assert document._s.encryption is None and not document.is_modified()


@pytest.mark.parametrize("password, confirmation, code", [
    ("", "", "structure_bad_password"), ("é", "é", "structure_bad_password"),
    ("a", "b", "structure_password_mismatch"), (None, None, "structure_bad_request"),
    ("x" * 41, "x" * 41, "structure_bad_password")])
def test_a_password_refused(saved, base, password, confirmation, code):
    assert _code(partage.prepare, "copier", copy="protegee", password=password, confirmation=confirmation) == code
    assert not base.exists()


def _locked_pdf(user: str, owner: str, permissions: int = -1) -> bytes:
    with pymupdf.open(stream=_pdf(), filetype="pdf") as doc:
        return doc.tobytes(encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw=user, owner_pw=owner,
                           permissions=permissions)


def test_a_protected_document_keeps_its_protection_as_it_is_and_lighter():
    document.open_bytes(_locked_pdf("ouvre", "maitre"), "secret.pdf", password="ouvre")
    for how in ("telle", "allegee"):
        for chosen in (None, [0]):
            if chosen and how == "telle" or chosen:
                made = partage.prepare("copier", chosen=chosen, copy=how, confirm_unprotect=True)
            else:
                made = partage.prepare("copier", copy=how)
            with pymupdf.open(made["path"]) as copy:
                assert copy.needs_pass and copy.authenticate("ouvre")
                assert copy.page_count == (1 if chosen else 3)
    # another password than the owner's: its restrictions are not ours to replace
    assert _code(partage.prepare, "copier", copy="protegee", password=SECRET,
                 confirmation=SECRET) == "share_already_protected"


def test_a_copy_forbidden_is_asked_before_word_and_excel():
    document.open_bytes(_locked_pdf("", "maitre", pymupdf.PDF_PERM_PRINT), "note.pdf")
    for action in ("word", "excel"):
        assert _code(partage.prepare, action) == "would_remove_protection"
    assert _code(partage.prepare, "copier", chosen=[0]) == "would_remove_protection"
    assert partage.prepare("copier")["name"] == "note.pdf"      # whole: the restrictions stay


def test_a_signature_lost_is_said(saved, monkeypatch):
    monkeypatch.setattr(document._s, "signed", True)
    assert partage.prepare("copier")["signature_lost"] is False
    assert partage.prepare("copier", chosen=[0])["signature_lost"] is True


# ---- the folder of the document --------------------------------------------------------------------

def test_the_folder_of_a_saved_document_is_its_own(saved, base):
    made = partage.prepare("dossier")
    assert made["own"] and made["path"] == str(saved) and not base.exists()
    assert not partage.prepare("dossier", chosen=[0])["own"]
    _turn()
    assert not partage.prepare("dossier")["own"]


# ---- Word and Excel -------------------------------------------------------------------------------

def test_word_gets_the_pages_chosen_in_a_file_to_save_elsewhere(saved):
    made = partage.prepare("word", chosen=[1])
    assert made["name"] == "Contrat été.docx" and made["kind"] == "docx"
    with zipfile.ZipFile(made["path"]) as pack:
        text = pack.read("word/document.xml").decode()
    assert "page 2" in text and "page 1" not in text
    assert not os.access(made["path"], os.W_OK)


def _sheets(path: str) -> list[tuple[str, str]]:
    from lxml import etree

    ns = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
    with zipfile.ZipFile(path) as pack:
        names = etree.fromstring(pack.read("xl/workbook.xml")).xpath("//m:sheet/@name", namespaces=ns)
        assert {"xl/styles.xml", "[Content_Types].xml"} <= set(pack.namelist())
        return [(name, pack.read(f"xl/worksheets/sheet{n}.xml").decode()) for n, name in enumerate(names, 1)]


def test_excel_gets_a_sheet_per_table_and_one_for_a_table_over_pages():
    document.open_bytes(e74_pdfs.long_table(3), "stock.pdf")
    made = partage.prepare("excel")
    sheets = _sheets(made["path"])
    assert [n for n, _ in sheets] == ["Tableau 1 (page 1)"] and made["tables"] == 1
    assert sheets[0][1].count("<row ") == len(e74_pdfs.long_rows(3))
    # the middle page only: its piece, never the rows of the pages left out
    middle = _sheets(partage.prepare("excel", chosen=[1])["path"])
    assert [n for n, _ in middle] == ["Tableau 1 (page 2)"]
    assert middle[0][1].count("<row ") < sheets[0][1].count("<row ")


def test_the_workbook_of_several_tables_opens():
    from app.engine import tableaux

    def cell(text):
        return {"text": text, "cs": 1, "rs": 1}

    data = tableaux.workbook([("Un", [[cell("a"), cell("12,5")]]), ("Deux", [[cell("=1+1")]])])
    with zipfile.ZipFile(io.BytesIO(data)) as pack:
        assert pack.testzip() is None
        assert "=1+1" in pack.read("xl/worksheets/sheet2.xml").decode()
        assert "<f" not in pack.read("xl/worksheets/sheet2.xml").decode()     # a text, never a formula


def test_no_table_is_said(saved, base):
    assert _code(partage.prepare, "excel") == "share_no_table"
    assert [n for n in os.listdir(partage._home) if n != partage.LOCK] == []      # nothing is left


# ---- names ----------------------------------------------------------------------------------------

@pytest.mark.parametrize("name, clean", [
    ("facture.pdf", "facture"), ("a/b\\c:d*?.pdf", "a b c d"), ("con.pdf", "document"), ("", "document"),
    ("  ..  .pdf", "document"), ("fdp\u202efac.pdf", "fdpfac"), ("a\nb.pdf", "ab"), ("x" * 300 + ".pdf", "x" * 120),
    ("Été, l'an « 2026 ».PDF", "Été, l'an « 2026 »"), ('" & calc.exe & "', "& calc.exe &"),
    ("point final. .pdf", "point final")])
def test_clean_names(name, clean):
    assert partage.clean_name(name) == clean


# ---- the folder of the copies ----------------------------------------------------------------------

def test_the_last_copies_stay_and_the_others_go(saved):
    made = [partage.prepare("copier")["path"] for _ in range(partage.KEEP + 2)]
    assert [os.path.exists(p) for p in made] == [False] * 2 + [True] * partage.KEEP


def test_the_next_start_erases_the_copies_of_a_window_closed(saved, base, tmp_path):
    made = partage.prepare("word")["path"]                         # a read-only file goes too
    mine = Path(partage._home)
    dead = base / "424242-abcdef"
    dead.mkdir()
    (dead / partage.LOCK).write_bytes(b"")
    (dead / "1").mkdir()
    old = dead / "1" / "vieux.docx"
    old.write_bytes(b"x")
    old.chmod(0o444)
    alive = base / "515151-abcdef"
    alive.mkdir()
    script = "import sys,time; f=open(sys.argv[1],'wb'); print('ok',flush=True); time.sleep(60)"
    holder = subprocess.Popen([sys.executable, "-c", script, str(alive / partage.LOCK)], stdout=subprocess.PIPE)
    try:
        assert holder.stdout.readline().strip() == b"ok"
        foreign = base / "autre chose"
        foreign.mkdir()
        assert partage.sweep() == 1
        assert not dead.exists() and alive.exists() and foreign.exists()
        assert mine.exists() and os.path.exists(made)              # the copies of this window stay
    finally:
        holder.kill()
        holder.wait()
        holder.stdout.close()
    # the interpreter behind the launcher of the .venv ends an instant after it
    limit = time.monotonic() + 10
    while partage.sweep() == 0 and time.monotonic() < limit:
        time.sleep(0.05)
    assert not alive.exists()


def test_the_sweep_never_follows_a_link(base, tmp_path):
    outside = tmp_path / "ailleurs"
    outside.mkdir()
    (outside / "précieux.pdf").write_bytes(b"x")
    base.mkdir()
    link = base / "424242-abcdef"
    if sys.platform == "win32":
        import _winapi

        _winapi.CreateJunction(str(outside), str(link))
    else:
        link.symlink_to(outside)
    assert partage.sweep() == 0
    assert (outside / "précieux.pdf").exists()


def test_one_share_at_a_time_and_a_share_stopped_leaves_nothing(saved, monkeypatch):
    with partage.alone():
        assert _code(partage.alone().__enter__) == "share_busy"
        partage.cancel()
        assert _code(partage.prepare, "copier") == "share_cancelled"
        assert [n for n in os.listdir(partage._home) if n != partage.LOCK] == []
    with partage.alone():
        partage.prepare("copier")


# ---- the routes ------------------------------------------------------------------------------------

@pytest.fixture
def hands(monkeypatch):
    calls = []
    for name in ("share", "mail"):
        monkeypatch.setattr(partage_windows, name, lambda path, title, name=name: calls.append((name, path, title)))
    for name in ("copy_file", "show", "open_file"):
        monkeypatch.setattr(partage_windows, name, lambda path, name=name: calls.append((name, path)))
    monkeypatch.setattr(partage_windows, "share_ready", lambda: True)
    monkeypatch.setattr(partage_windows, "mail_ready", lambda: True)
    monkeypatch.setattr(partage_windows, "opens", lambda extension: True)
    return calls


def _call(server, path="", body=None, token=True):
    request = urllib.request.Request(f"{server.url}/api/partage{path}",
                                     data=None if body is None else json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json",
                                              **({"X-Editor-Token": server.token} if token else {})})
    try:
        with e43_pdfs._one_send_opener().open(request, timeout=60) as reply:   # refused before its body is read
            return reply.status, json.loads(reply.read())
    except urllib.error.HTTPError as error:
        raw = error.read()
        return error.code, json.loads(raw) if raw.startswith(b"{") else {}


def test_each_action_hands_its_file_over(make_server, hands, base, monkeypatch):
    document.open_bytes(e74_pdfs.long_table(2), "stock.pdf")
    server = make_server()
    status, ready = _call(server)
    assert status == 200 and ready == {"name": "stock.pdf", "application": True, "mail": True, "word": True,
                                       "excel": True}
    rev = document._s.revision
    for action, hand, name in (("application", "share", "stock.pdf"), ("mail", "mail", "stock.pdf"),
                               ("copier", "copy_file", "stock.pdf"), ("word", "open_file", "stock.docx"),
                               ("excel", "open_file", "stock.xlsx"), ("dossier", "show", "stock.pdf")):
        status, reply = _call(server, body={"action": action, "revision": rev})
        assert status == 200, reply
        assert "path" not in reply and reply["name"] == name
        assert hands[-1][0] == hand and os.path.basename(hands[-1][1]) == name
        assert Path(hands[-1][1]).is_relative_to(base)


def test_what_the_pc_cannot_do_is_refused_before_any_copy(make_server, hands, base, monkeypatch):
    document.open_bytes(_pdf(), "a.pdf")
    server = make_server()
    monkeypatch.setattr(partage_windows, "mail_ready", lambda: False)
    monkeypatch.setattr(partage_windows, "share_ready", lambda: False)
    monkeypatch.setattr(partage_windows, "opens", lambda extension: False)
    rev = document._s.revision
    for action, code in (("mail", "share_no_mail"), ("application", "share_no_pane"), ("word", "share_no_word"),
                         ("excel", "share_no_excel")):
        assert _call(server, body={"action": action, "revision": rev})[1]["error"] == code
    assert hands == [] and not base.exists()

    def refuses(path):
        raise partage_windows.HandError("the clipboard is held")

    monkeypatch.setattr(partage_windows, "copy_file", refuses)
    status, reply = _call(server, body={"action": "copier", "revision": rev})
    assert (status, reply["error"]) == (409, "share_refused")


def test_the_routes_ask_the_token_and_a_strict_body(make_server, hands):
    server = make_server()
    assert _call(server, body={"action": "copier", "revision": 1})[1]["error"] == "no_document"
    document.open_bytes(_pdf(), "a.pdf")
    rev = document._s.revision
    for path, body in (("", None), ("", {"action": "copier", "revision": rev}), ("/avancement", None),
                       ("/annuler", {})):
        assert _call(server, path, body, token=False)[0] in (401, 403)
    for body in ({"action": "effacer", "revision": rev}, {"action": "copier"}, [], {"action": "copier",
                 "revision": rev, "path": "C:/x.pdf"}, {"action": "copier", "revision": rev, "pages": ["1"]},
                 {"action": "copier", "revision": rev, "copy_as": "autre"},
                 {"action": "copier", "revision": rev, "confirm_unprotect": 1}):
        status, reply = _call(server, body=body)
        assert (status, reply["error"]) == (422, "share_bad_request"), reply
    assert hands == []


def test_the_password_is_in_no_reply(make_server, hands):
    document.open_bytes(_pdf(), "a.pdf")
    server, rev = make_server(), document._s.revision
    good = {"action": "copier", "revision": rev, "copy_as": "protegee", "password": SECRET, "confirmation": SECRET}
    replies = [_call(server, body=good), _call(server, body={**good, "confirmation": "x"}),
               _call(server, body={**good, "password": "é" + SECRET}), _call(server, body={**good, "password": [SECRET]})]
    assert [r[0] for r in replies] == [200, 400, 400, 422]
    assert SECRET not in json.dumps(replies, ensure_ascii=False)


def test_the_module_of_windows_never_builds_a_command_line():
    source = Path(partage_windows.__file__).read_text(encoding="utf-8")
    assert "shell=True" not in source and "os.system" not in source
    for word in ("socket", "http", "urllib", "requests"):
        assert f"import {word}" not in source + Path(partage.__file__).read_text(encoding="utf-8")


# ---- the passage shown by the search ---------------------------------------------------------------

def test_a_hit_comes_with_the_words_around_it():
    with pymupdf.open() as doc:
        page = doc.new_page()
        page.insert_text((40, 80), "Le montant de la Facturé numéro 12 est dû avant la fin du mois de janvier 2027", fontsize=9)
        page.insert_text((40, 100), "facture", fontsize=9)
        document.open_bytes(doc.tobytes(), "a.pdf")
    first, second = recherche.find("facture")["hits"]
    before, found, after = first["text"]
    assert (before, found) == ("Le montant de la ", "Facturé") and after.startswith(" numéro 12 est") and after.endswith("…")
    assert not after[:-1].endswith(" ") and second["text"][1:] == ["facture", ""]
    assert second["text"][0].startswith("…") and len(second["text"][0]) <= recherche.BEFORE + 1

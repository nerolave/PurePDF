"""Step 88, the private notes: encrypted in the PDF, read by their password only, and neither the
password nor the clear text anywhere on the disk, in a log or in a reply."""

from __future__ import annotations

import contextlib
import base64
import http.client
import json
import logging

import pymupdf
import pytest

from app.engine import annoter, document, secours
from app.engine.document import DocumentError
from fixtures import e06_pdfs, e88_pdfs

SECRET = "Question tombee en 2024"
PASSWORD = "Mot-de-passe-de-test"


@pytest.fixture
def note() -> str:
    document.open_bytes(e88_pdfs.lesson_pdf(), name="cours.pdf", discard=True)
    return annoter.comment(SECRET, point={"page": 0, "x": 100, "y": 200}, author="Léa", password=PASSWORD)[0]


def sealed() -> str:
    doc = document._s.doc
    (xref,) = [a.xref for a in doc[0].annots()]
    return doc.xref_get_key(xref, annoter.PRIVATE_KEY)[1]


def code_of(fn, *args, **kwargs) -> str:
    with pytest.raises(DocumentError) as e:
        fn(*args, **kwargs)
    assert SECRET not in str(e.value.detail) and PASSWORD not in str(e.value.detail)
    return e.value.code


def test_another_reader_and_the_raw_file_only_say_that_there_is_a_note(note):
    data = document._s.doc.tobytes()
    other = pymupdf.open("pdf", data)
    (annot,) = other[0].annots()
    assert annot.info["content"] == "Note privée PurePDF" and annot.info["title"] == ""
    for text in (SECRET, PASSWORD, "Question", "Léa", base64.b64encode(SECRET.encode()).decode()[:20]):
        assert not e06_pdfs.file_holders(data, text)
    (it,) = annoter.listing()["items"]
    assert it["private"] and it["text"] == "" and it["comment"] and SECRET not in json.dumps(it)


def test_its_password_opens_it_and_another_one_says_so(note):
    got = annoter.open_private(PASSWORD)
    assert (got["texts"], got["locked"], got["damaged"]) == ({note: SECRET}, [], [])
    assert code_of(annoter.open_private, PASSWORD + "x") == "annoter_wrong_password"
    assert code_of(annoter.open_private, "") == "annoter_password_required"
    assert code_of(annoter.open_private, None) == "annoter_password_required"


def test_an_accent_typed_another_way_is_the_same_password():
    document.open_bytes(e88_pdfs.lesson_pdf(), name="cours.pdf", discard=True)
    annoter.comment(SECRET, point={"page": 0, "x": 1, "y": 1}, password="été 2024 !")
    assert list(annoter.open_private("e\u0301te\u0301 2024 !")["texts"].values()) == [SECRET]


def test_salt_and_nonce_are_new_at_every_writing(note):
    first = base64.b64decode(sealed())
    annoter.change(note, text=SECRET, password=PASSWORD)
    second = base64.b64decode(sealed())
    assert first[:4] == second[:4] == b"PPN1" and len(first) == len(second)
    assert first[4:20] != second[4:20] and first[20:32] != second[20:32] and first[32:] != second[32:]


def test_the_length_of_the_file_says_little_about_the_text():
    assert len(annoter._seal("a", b"k")) == len(annoter._seal("a" * 250, b"k"))


def test_two_notes_of_two_passwords_open_apart(note):
    (other,) = annoter.comment("Autre", point={"page": 0, "x": 50, "y": 250}, password="autre-mot-de-passe")
    got = annoter.open_private(PASSWORD)
    assert (got["texts"], got["locked"], got["damaged"]) == ({note: SECRET}, [other], [])
    assert annoter.open_private(PASSWORD, [note])["locked"] == []


def test_only_its_password_changes_it(note):
    before = sealed()
    assert code_of(annoter.change, note, text="Remplace", password="mauvais mot") == "annoter_wrong_password"
    assert code_of(annoter.change, note, text="Remplace") == "annoter_password_required"
    assert sealed() == before
    annoter.change(note, text="Remplace", password=PASSWORD)
    assert annoter.open_private(PASSWORD)["texts"] == {note: "Remplace"}
    document.undo()
    assert annoter.open_private(PASSWORD)["texts"] == {note: SECRET}


def test_a_note_is_removed_without_its_password_and_leaves_nothing(note):
    value = sealed()
    annoter.remove([note])
    assert annoter.listing()["items"] == []
    assert not e06_pdfs.file_holders(document._s.doc.tobytes(), value[:60])


@pytest.mark.parametrize("password,code", [("court", "annoter_password_short"), ("a" * 201, "annoter_password_long"),
                                           ("", "annoter_password_required"), (12345678, "annoter_password_required"),
                                           ("\ud800 mot de passe", "invalid_input")])
def test_a_password_that_does_not_fit_writes_nothing(password, code):
    document.open_bytes(e88_pdfs.lesson_pdf(), name="cours.pdf", discard=True)
    assert code_of(annoter.comment, SECRET, point={"page": 0, "x": 1, "y": 1}, password=password) == code
    assert not document.info()["modified"]


@pytest.mark.parametrize("value", ["abc", "PPN1", "é" * 40, base64.b64encode(b"PPN9" + b"\0" * 90).decode(),
                                   base64.b64encode(b"PPN1" + b"\0" * 10).decode(), "A" * 300_000],
                         ids=["short", "name", "accents", "version", "cut", "huge"])
def test_a_hostile_or_damaged_note_is_refused(note, value):
    doc = document._s.doc
    (xref,) = [a.xref for a in doc[0].annots()]
    doc.xref_set_key(xref, annoter.PRIVATE_KEY, pymupdf.get_pdf_str(value))
    assert code_of(annoter.open_private, PASSWORD) == "annoter_private_damaged"
    assert code_of(annoter.change, note, text="x", password=PASSWORD) == "annoter_private_damaged"


def test_a_note_altered_in_the_file_never_opens(note):
    blob = bytearray(base64.b64decode(sealed()))
    blob[40] ^= 1
    doc = document._s.doc
    (xref,) = [a.xref for a in doc[0].annots()]
    doc.xref_set_key(xref, annoter.PRIVATE_KEY, pymupdf.get_pdf_str(base64.b64encode(blob).decode()))
    assert code_of(annoter.open_private, PASSWORD) == "annoter_wrong_password"


def test_a_protected_document_keeps_its_private_notes(tmp_path):
    data = e88_pdfs.lesson_pdf(encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="ouvrir", owner_pw="ouvrir")
    path = tmp_path / "protege.pdf"
    path.write_bytes(data)
    document.open_path(str(path), password="ouvrir")
    (note,) = annoter.comment(SECRET, point={"page": 0, "x": 100, "y": 200}, password=PASSWORD)
    document.save()
    document.open_path(str(path), password="ouvrir", discard=True)
    assert annoter.open_private(PASSWORD)["texts"] == {note: SECRET}


def test_nothing_of_a_private_note_is_written_or_said(make_server, tmp_path, monkeypatch, caplog, capfd):
    """The whole path by the routes, then every file of the folders of the editor searched raw."""
    monkeypatch.setenv("EDITEUR_PDF_PREFERENCES", str(tmp_path / "reglages" / "preferences.json"))
    monkeypatch.setenv("EDITEUR_PDF_SECOURS_DELAI", "1")
    monkeypatch.setenv("TEMP", str(tmp_path / "temp"))
    monkeypatch.setenv("TMP", str(tmp_path / "temp"))
    (tmp_path / "temp").mkdir()
    (tmp_path / "reglages").mkdir()
    caplog.set_level(logging.DEBUG)
    server = make_server()
    path = tmp_path / "cours.pdf"
    path.write_bytes(e88_pdfs.lesson_pdf())
    document.open_path(str(path))
    said = []

    def call(route: str, body: dict | bytes) -> tuple[int, dict | str]:
        link = http.client.HTTPConnection("127.0.0.1", server.port, timeout=30)
        link.request("POST", "/api/annoter/" + route, body if isinstance(body, bytes) else json.dumps(body),
                     {**server.headers(), "Content-Type": "application/json"})
        reply = link.getresponse()
        text = reply.read().decode()
        if route != "private/open":
            said.append(text)
        return reply.status, json.loads(text) if text[:1] == "{" else text

    point = {"page": 0, "x": 90, "y": 90}
    status, made = call("comment", {"text": SECRET, "point": point, "password": PASSWORD})
    assert status == 200 and len(made["created"]) == 1
    ident = made["created"][0]
    # refusals: a wrong password, a wrong type, a body cut in the middle, a failure of the engine
    assert call("change", {"id": ident, "text": SECRET, "password": PASSWORD + "?"})[0] == 403
    assert call("comment", {"text": SECRET, "point": "?", "password": PASSWORD})[0] == 400
    assert call("comment", json.dumps({"text": SECRET, "password": PASSWORD}).encode()[:-1])[0] == 422
    with monkeypatch.context() as broken:
        broken.setattr(annoter, "_note", lambda *a: (_ for _ in ()).throw(RuntimeError("broken")))
        assert call("comment", {"text": SECRET, "point": point, "password": PASSWORD})[0] == 422
    status, texts = call("private/open", {"password": PASSWORD})
    assert status == 200 and texts["texts"] == {ident: SECRET}
    assert call("change", {"id": ident, "text": SECRET + " bis", "password": PASSWORD})[0] == 200
    secours.tick(0.0)
    secours.tick(1e9)
    copies = list((tmp_path / "reglages" / "secours").glob("*.pdf"))
    assert len(copies) == 1
    files = [p for p in tmp_path.rglob("*") if p.is_file()]
    kept = {}   # the copy goes with the save
    for p in files:
        # a temporary file of the rescue, in the background, is renamed between the list and the reading
        with contextlib.suppress(FileNotFoundError):
            if p.suffix != ".lock":
                kept[p] = p.read_bytes()
    assert copies[0] in kept
    document.save()
    document.undo()
    kept[path] = path.read_bytes()
    assert any(p.name == "journal.txt" for p in kept)
    out = capfd.readouterr()
    for secret in (SECRET, PASSWORD):
        forms = [secret.encode(), secret.encode("utf-16-le"), secret.encode("utf-16-be"), secret.encode().hex().encode()]
        for file, data in kept.items():
            assert not any(f in data for f in forms), file
            if file.suffix == ".pdf":
                assert not e06_pdfs.file_holders(data, secret), file
        assert not any(secret in text for text in said)
        assert secret not in caplog.text and secret not in out.out + out.err
        # the undo history lives in memory: encrypted there too
        steps = document._s.undo + document._s.redo
        assert steps and not any(e06_pdfs.file_holders(bytes(step[2]), secret) for step in steps)


def test_the_seal_of_the_list_tells_two_writings_apart_and_nothing_else(note):
    """The page reads a note again when its seal changes (undo, redo, a change)."""
    def seal() -> str:
        return next(it["seal"] for it in annoter.listing()["items"] if it["id"] == note)

    first = seal()
    assert len(first) == 22 and first in sealed() and seal() == first
    annoter.change(note, None, None, "un autre texte", PASSWORD)
    second = seal()
    assert second != first
    document.undo()
    assert seal() == first


def test_many_notes_are_opened_by_batches(note, monkeypatch):
    other = annoter.comment("Deux", point={"page": 0, "x": 100, "y": 250}, password=PASSWORD)[0]
    monkeypatch.setattr(annoter, "OPEN_SECONDS", -1)
    got = annoter.open_private(PASSWORD)
    assert got["texts"] == {} and sorted(got["left"]) == sorted([note, other])
    monkeypatch.undo()
    assert annoter.open_private(PASSWORD, got["left"])["left"] == []

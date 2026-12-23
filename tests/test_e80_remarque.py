"""Step 80: the remark prepared by app/routes/remarque.py (recipe points 2 to 6).

Nothing is ever opened: ``liens._open_external`` is replaced by a record in every test.
"""

from __future__ import annotations

import socket
import sys
from urllib.parse import parse_qsl, unquote, urlsplit

import pymupdf
import pytest

from app import __version__
from app.engine import document, liens
from app.routes import remarque

ALL = ["version", "systeme", "forme", "echelle"]
HEADERS = {"X-Editor-Token": "t80"}


@pytest.fixture
def opened(monkeypatch):
    seen = []
    monkeypatch.setattr(liens, "_open_external", seen.append)
    return seen


@pytest.fixture
def client(tmp_path, monkeypatch, opened):
    from fastapi.testclient import TestClient

    from app.server import create_app
    monkeypatch.setenv("EDITEUR_PDF_PREFERENCES", str(tmp_path / "preferences.json"))
    return TestClient(create_app(token="t80", port=8080), base_url="http://127.0.0.1:8080",
                      headers=HEADERS, raise_server_exceptions=False)


def body(**changes):
    return {"genre": "bug", "titre": "Le bouton ne répond pas", "texte": "Quand je clique\nrien.",
            "infos": ALL, "echelle": 125, **changes}


def send(client, to, **changes):
    return client.post("/api/remarque/ouvrir", json=body(vers=to, **changes))


def parts(uri):
    return urlsplit(uri), parse_qsl(urlsplit(uri).query, keep_blank_values=True, strict_parsing=True)


# ---- the two destinations ------------------------------------------------------------------------

def test_github_opens_a_filled_ticket_of_the_repository(client, opened):
    assert send(client, "github").json() == {"opened": "github"}
    (uri,) = opened
    split, fields = parts(uri)
    assert (split.scheme, split.netloc, split.path, split.fragment) == \
        ("https", "github.com", "/nerolave/PurePDF/issues/new", "")
    assert [k for k, _ in fields] == ["title", "body"]
    assert fields[0][1] == "Problème\u00a0: Le bouton ne répond pas"
    text = fields[1][1]
    assert text.startswith("Quand je clique\nrien.\n\n")
    assert f"PurePDF {__version__}, " in text and text.endswith("affichage 125\u00a0%")


def test_mail_opens_a_written_message_to_the_address_of_purepdf(client, opened):
    assert send(client, "mail", genre="idee").json() == {"opened": "mail"}
    (uri,) = opened
    split, fields = parts(uri)
    assert (split.scheme, split.netloc, split.path, split.fragment) == \
        ("mailto", "", "purepdf.contact@gmail.com", "")
    assert [k for k, _ in fields] == ["subject", "body"]
    assert fields[0][1] == "PurePDF, Idée\u00a0: Le bouton ne répond pas"
    assert fields[1][1].startswith("Quand je clique\r\nrien.\r\n\r\nPurePDF ")


HOSTILE = [
    "x&cc=autre@exemple.fr", "x?to=autre@exemple.fr", "x\r\nBcc: autre@exemple.fr", "x%0D%0ABcc: autre@exemple.fr",
    "x&body=y&subject=z#ancre", "x%26cc%3Dautre@exemple.fr", "\u2028Cc: a@b.fr", 'x" --option "y', "x\x00y\x1b\x85",
    "\u202eabc\u202c\u2066d\u2069", "a;b,c@d.fr", "\ud83d\ude00 émoji",
]


@pytest.mark.parametrize("to", ["mail", "github"])
@pytest.mark.parametrize("text", HOSTILE)
def test_no_text_adds_a_recipient_a_field_or_a_header(client, opened, to, text):
    text = text.encode("utf-16", "surrogatepass").decode("utf-16")
    assert send(client, to, titre="t " + text, texte="d " + text).status_code == 200
    (uri,) = opened
    split, fields = parts(uri)
    assert len(fields) == 2 and not split.fragment
    assert (split.netloc + split.path) == ("purepdf.contact@gmail.com" if to == "mail"
                                          else "github.com/nerolave/PurePDF/issues/new")
    assert uri.isascii() and not any(c in uri for c in ' "\r\n\x00<>')
    title, written = fields[0][1], fields[1][1]
    assert not any(ord(c) < 32 or 127 <= ord(c) < 160 or c in "\u2028\u2029\u202e\u202c\u2066\u2069" for c in title)
    assert not any((ord(c) < 32 and c not in "\r\n") or c in "\u202e\u2066" for c in written)
    # one decoding gives back what was typed, never something to decode a second time
    if "%" in text:
        assert text.replace("\r\n", " ") in title


@pytest.mark.parametrize("changes", [
    {"vers": "https://exemple.fr"}, {"vers": "autre@exemple.fr"}, {"vers": None}, {"adresse": "autre@exemple.fr"},
    {"uri": "https://exemple.fr"}, {"mail": "autre@exemple.fr"}, {"genre": "bug&cc=x"}, {"infos": ["chemin"]},
    {"infos": ["version"] * 5}, {"echelle": "125"}, {"echelle": 0}, {"echelle": 1e9}, {"titre": None}, {"texte": 3},
])
def test_the_page_can_give_no_other_destination_nor_fact(client, opened, changes):
    reply = client.post("/api/remarque/ouvrir", json={**body(vers="mail"), **changes})
    assert reply.status_code == 422 and reply.json()["error"] == "bad_request"
    assert "exemple.fr" not in reply.text and opened == []


def test_the_token_is_required(client, opened):
    for method, path in (("GET", ""), ("POST", "/texte"), ("POST", "/ouvrir")):
        assert client.request(method, "/api/remarque" + path, headers={"X-Editor-Token": "x"},
                              json=body(vers="mail")).status_code == 403
    assert opened == []


# ---- the technical facts -------------------------------------------------------------------------

def test_what_is_shown_is_what_is_written_and_each_fact_can_be_left_out(client):
    got = client.get("/api/remarque").json()
    assert got["mail"] == "purepdf.contact@gmail.com"
    shown = {f["key"]: f["text"] for f in got["infos"]}
    assert list(shown) == ["version", "systeme", "forme"]
    assert shown["version"] == f"PurePDF {__version__}" and shown["forme"] == "kit Python"
    shown["echelle"] = "affichage 125\u00a0%"
    for left_out in ALL:
        text = client.post("/api/remarque/texte", json=body(infos=[k for k in ALL if k != left_out])).json()["text"]
        assert text.split("\n")[-1] == ", ".join(v for k, v in shown.items() if k != left_out)
    bare = client.post("/api/remarque/texte", json=body(infos=[])).json()["text"]
    assert bare == "Problème\u00a0: Le bouton ne répond pas\n\nQuand je clique\nrien."


@pytest.mark.parametrize("genre", ["bug", "idee", "autre"])
def test_the_version_goes_with_every_kind(client, genre):
    assert f"PurePDF {__version__}" in client.post("/api/remarque/texte", json=body(genre=genre)).json()["text"]


def test_the_shape_of_the_executable(tmp_path, monkeypatch):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(tmp_path / "PurePDF.exe"))
    assert remarque.facts()["forme"] == "version sans installation"
    (tmp_path / "unins000.exe").touch()
    assert remarque.facts()["forme"] == "version installée"


# ---- nothing of a document, no connection ----------------------------------------------------------

def test_nothing_of_the_open_document_enters_the_remark(client, opened, tmp_path, monkeypatch):
    folder = tmp_path / "DossierSecret"
    folder.mkdir()
    with pymupdf.open() as doc:
        doc.new_page().insert_text((72, 72), "ContenuSecret")
        doc.set_metadata({"title": "TitreSecret"})
        doc.save(folder / "NomSecret.pdf")
    document.open_path(str(folder / "NomSecret.pdf"))
    try:
        for to in ("mail", "github"):
            assert send(client, to).status_code == 200
        said = unquote(" ".join(opened)) + client.get("/api/remarque").text \
            + client.post("/api/remarque/texte", json=body()).text

        def fails(_uri):
            raise OSError(2, "introuvable", str(folder / "NomSecret.pdf"))
        monkeypatch.setattr(liens, "_open_external", fails)
        refused = send(client, "mail")
        assert refused.json()["error"] == "remarque_open_failed"
        said += refused.text
        assert "Secret" not in said and str(tmp_path) not in said and "Users" not in said
    finally:
        document.close()


def test_purepdf_opens_no_connection(opened, monkeypatch):
    def forbidden(*_args, **_kw):
        raise AssertionError("a connection was asked")
    monkeypatch.setattr(socket, "socket", forbidden)
    monkeypatch.setattr(socket, "create_connection", forbidden)
    monkeypatch.setattr(socket, "getaddrinfo", forbidden)
    for to in ("mail", "github"):
        remarque.post_open(remarque.Sending(**body(vers=to)))
    assert len(opened) == 2


# ---- the length --------------------------------------------------------------------------------------

@pytest.mark.parametrize("to", ["mail", "github"])
def test_the_limit_is_exact_and_nothing_is_cut(client, opened, to):
    limit = remarque.MAX_ADDRESS[to]
    assert send(client, to, texte="a").status_code == 200
    room = limit - len(opened.pop()) + 1
    assert send(client, to, texte="a" * room).status_code == 200
    (uri,) = opened
    assert len(uri) == limit and "a" * room in uri
    opened.clear()
    refused = send(client, to, texte="a" * (room + 1))
    assert refused.status_code == 422
    assert refused.json()["error"] == "remarque_too_long" and refused.json()["over"] == 1
    assert opened == []
    whole = client.post("/api/remarque/texte", json=body(texte="é" * 50_000)).json()["text"]
    assert "é" * 50_000 in whole


def test_a_remark_too_long_says_by_how_much(client, opened):
    text = "La fenêtre se ferme, puis rien ne répond.\n" * 200
    over = send(client, "mail", texte=text).json()["over"]
    assert 0 < over < len(text)
    assert send(client, "mail", texte=text.strip()[:-over]).status_code == 200


def test_the_refusals_have_their_code(client, opened, monkeypatch):
    def code(**changes):
        reply = send(client, "mail", **changes)
        assert reply.status_code == 422
        return reply.json()["error"]
    assert code(titre=" \r\n\t\u202e") == "remarque_empty"
    assert code(titre="\u200b \ufeff") == "remarque_empty"
    assert code(titre="t" * 201) == "remarque_title_too_long"
    assert client.post("/api/remarque/texte", json=body(texte="t" * 100_001)).json()["error"] == "remarque_too_long"

    def refuses(uri):
        raise ValueError("startfile: filepath too long for Windows")
    monkeypatch.setattr(liens, "_open_external", refuses)
    assert code() == "remarque_open_failed"

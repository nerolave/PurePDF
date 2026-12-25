"""Step 88, the routes of /api/annoter/ and the settings of the annotations."""

from __future__ import annotations

import http.client
import json

import pymupdf
import pytest

from app.engine import document, selection
from app.routes import annoter as routes
from fixtures import e88_pdfs


@pytest.fixture
def call(make_server, monkeypatch):
    monkeypatch.setenv("USERNAME", "lea")
    server = make_server()
    document.open_bytes(e88_pdfs.lesson_pdf(2), name="cours.pdf", discard=True)

    def run(method: str, path: str, body=None, token: bool = True, raw: bool = False):
        link = http.client.HTTPConnection("127.0.0.1", server.port, timeout=30)
        link.request(method, path, json.dumps(body) if body is not None else None,
                     {"Content-Type": "application/json", **(server.headers() if token else {})})
        reply = link.getresponse()
        data = reply.read()
        return (reply.status, data) if raw else (reply.status, json.loads(data) if data[:1] in b"{[" else data)

    run.token = server.token
    return run


def part(word: str, page: int = 0) -> dict:
    return {"page": page, "boxes": [w[:5] for w in selection.layer(page)["words"] if w[5] == word][:1]}


def test_the_path_of_an_annotation(call):
    rev = document.info()["revision"]
    status, made = call("POST", "/api/annoter/highlight", {"parts": [part("systole")], "color": "green", "revision": rev})
    assert status == 200 and made["revision"] > rev and made["can_undo"]
    (mark,) = made["created"]
    assert call("POST", "/api/annoter/strike", {"parts": [part("sang")]})[0] == 200
    assert call("POST", "/api/annoter/comment", {"text": "Vu", "point": {"page": 1, "x": 9, "y": 9}})[0] == 200
    status, got = call("GET", f"/api/annoter/list?rev={document.info()['revision']}")
    assert [(it["kind"], it["author"]) for it in got["items"]] == [("strikeout", "lea"), ("highlight", "lea"), ("note", "lea")]
    assert call("POST", "/api/annoter/change", {"id": mark, "color": "pink"})[0] == 200
    assert call("POST", "/api/annoter/remove", {"ids": [mark]})[1]["created"] == []
    assert call("GET", f"/api/annoter/list?rev={rev}")[1]["error"] == "stale_revision"


def test_the_mark_by_the_routes(call):
    m = call("POST", "/api/annoter/mark")[1]["mark"]
    call("POST", "/api/annoter/highlight", {"parts": [part("systole")]})
    status, got = call("GET", f"/api/annoter/mark/{m}")
    assert status == 200 and len(got["ids"]) == 1 and got["changed"]
    status, info = call("POST", f"/api/annoter/mark/{m}/drop")
    assert status == 200 and not info["modified"]
    assert call("GET", "/api/annoter/mark/99")[1]["error"] == "annoter_unknown_mark"


@pytest.mark.parametrize("route", ["highlight", "strike", "comment", "change", "remove", "private/open"])
def test_a_wrong_body_is_a_coded_refusal(call, route):
    for body in (None, [], "x", {}, {"parts": 3, "ids": 3, "id": 3, "text": 3, "password": 3}):
        status, reply = call("POST", "/api/annoter/" + route, body)
        assert 400 <= status < 500 and reply["error"], (body, status, reply)


def test_every_route_asks_for_the_token(call):
    for method, path in (("GET", "/api/annoter/list"), ("POST", "/api/annoter/highlight"),
                         ("POST", "/api/annoter/private/open"), ("GET", "/api/annoter/settings"),
                         ("GET", "/api/document/page/0/print.png")):
        assert call(method, path, {} if method == "POST" else None, token=False)[0] == 403, path
    # the page image alone takes it in its address, as the other page images
    status, data = call("GET", f"/api/document/page/0/print.png?zoom=1&token={call.token}", token=False, raw=True)
    assert status == 200 and pymupdf.Pixmap(data).width == 420


def test_the_names_and_the_author_are_kept(call):
    got = call("GET", "/api/annoter/settings")[1]
    assert got == {"author": "lea", "hue": None, "names": {"yellow": "À retenir", "green": "Définition", "pink": "À revoir"}}
    assert not routes.store_path().exists(), "a reading creates nothing"
    got = call("PUT", "/api/annoter/settings", {"names": {"pink": "  Examen\n2025 <b> "}, "author": ""})[1]
    assert got == {"author": "", "hue": None, "names": {"yellow": "À retenir", "green": "Définition", "pink": "Examen 2025 <b>"}}
    assert call("GET", "/api/annoter/settings")[1] == got
    assert call("PUT", "/api/annoter/settings", {"names": {"pink": ""}})[1]["names"]["pink"] == "À revoir"
    call("POST", "/api/annoter/highlight", {"parts": [part("systole")]})
    assert call("GET", "/api/annoter/list")[1]["items"][0]["author"] == ""
    for wrong in ({}, {"blue": "x"}, {"names": {"blue": "x"}}, {"names": {"pink": 3}}, {"names": 3}, {"author": 3}):
        assert call("PUT", "/api/annoter/settings", wrong)[1]["error"] == "invalid_input"


@pytest.mark.parametrize("text", ["", "{", "[]", '{"names": 3, "author": 3}', "[" * 100_000],
                         ids=["empty", "cut", "list", "types", "deep"])
def test_a_damaged_file_of_settings_gives_the_defaults(call, text):
    routes.store_path().write_text(text, encoding="utf-8")
    assert call("GET", "/api/annoter/settings")[1]["names"] == routes.NAMES

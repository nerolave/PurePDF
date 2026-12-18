"""Defect B01 of step 19, the server side (recette point 14): the routes of the tools that
correct the text of the page refuse any write whose zone touches a text of the editor.

The refusal lived in the page only (app/static/overlay.js): a request that reached the
server while the page did not hold the list of the texts wrote over the text. Each route
is called here as the page calls it, over HTTP, with no page at all:

* /api/textedit/replace (« Corriger le texte », step 04) on a word of the text;
* /api/richtext/write (« Modifier la ligne », « Modifier le paragraphe », step 07) on its line;
* /api/ocr/fix (« Corriger le scan », step 05) on a text of the editor laid over a scan.

Each answers 409 ``textlayer_editor_text`` and nothing is written (revision, settings and
words of the text unchanged); a word away from any text of the editor is still corrected.
The page test of the same defect is tests/e2e/test_e19_b01_le_refus_de_corriger_de_la.py.
"""

from __future__ import annotations

import contextlib

import httpx
import pytest

from app.engine import ocr
from fixtures import e03_pdfs, e05_pdfs

CODE = "textlayer_editor_text"


@contextlib.contextmanager
def _client(make_server, data: bytes):
    server = make_server()
    with httpx.Client(base_url=server.url, headers=server.headers()) as client:
        r = client.post("/api/document/open-file", files={"file": ("p.pdf", data, "application/pdf")})
        assert r.status_code == 200, r.text
        yield client


def _add(client, page=0, x=120, y=200, text="Intouchable", size=16):
    r = client.post("/api/textlayer/add", json={"page": page, "x": x, "y": y, "text": text, "font": "helv",
                                                "size": size, "color": "#1e3c8c"})
    assert r.status_code == 200, r.text
    return next(o for o in client.post("/api/textlayer/list", json={}).json()["objects"] if o["id"] == r.json()["id"])


def _state(client):
    info = client.get("/api/document").json()
    objs = client.post("/api/textlayer/list", json={}).json()["objects"]
    return info["revision"], info["undo_label"], objs


def _centre(obj):
    r = obj["rect"]
    return [(r[0] + r[2]) / 2, (r[1] + r[3]) / 2]


def _passage(block, text):
    """The first passage of ``block`` with ``text``, as the page sends it (font by its id)."""
    s = block["spans"][0]
    return {"text": text, "font": s["font_id"], "size": s["size"], "bold": s["bold"], "italic": s["italic"],
            "underline": False, "color": s["color"]}


def _refused(r):
    assert r.status_code == 409, (r.status_code, r.text)
    assert r.json()["error"] == CODE, r.text


@pytest.mark.parametrize("page_no", [0, 1, 2])  # straight, turned by 90, turned by 270
def test_textedit_replace_refused_on_a_text_of_the_editor(make_server, page_no):
    with _client(make_server, e03_pdfs.pages_pdf()) as client:
        obj = _add(client, page=page_no)
        before = _state(client)
        r = client.post("/api/textedit/replace", json={"page": page_no, "points": [_centre(obj)],
                                                       "text": "Écrasé", "revision": before[0]})
        _refused(r)
        assert _state(client) == before
        located = client.post("/api/textedit/locate", json={"page": page_no, "points": [_centre(obj)]})
        assert located.json()["text"] == "Intouchable"


def test_textedit_replace_still_corrects_a_word_away_from_the_texts(make_server):
    with _client(make_server, e03_pdfs.pages_pdf()) as client:
        _add(client, y=400)
        words = client.post("/api/textedit/locate", json={"page": 0, "points": [[80, 78]]}).json()
        revision = _state(client)[0]
        r = client.post("/api/textedit/replace", json={"page": 0, "points": [[80, 78]], "text": "Texte",
                                                       "revision": revision})
        assert r.status_code == 200, (words, r.text)
        # a stale revision is still refused by the engine of step 04 itself
        r = client.post("/api/textedit/replace", json={"page": 0, "points": [[80, 78]], "text": "Texte",
                                                       "revision": revision})
        assert r.json()["error"] == "textedit_stale", r.text


@pytest.mark.parametrize("mode", ["ligne", "paragraphe"])
def test_richtext_write_refused_on_the_line_of_a_text_of_the_editor(make_server, mode):
    with _client(make_server, e03_pdfs.pages_pdf()) as client:
        obj = _add(client)
        before = _state(client)
        blocks = client.post("/api/richtext/analyze", json={"page": 0}).json()["blocks"]
        block = next(b for b in blocks if b["text"] == "Intouchable")
        r = client.post("/api/richtext/write", json={
            "page": 0, "lines": [ln["rect"] for ln in block["lines"]], "mode": mode, "revision": before[0],
            "passages": [_passage(block, "Écrasé")]})
        _refused(r)
        assert _state(client) == before
        assert obj in before[2]


def test_richtext_write_refused_on_a_line_that_holds_a_text_of_the_editor(make_server):
    """A text of the editor laid at the end of a line of the page reads as a part of that line:
    rewriting the paragraph would erase it with the line."""
    with _client(make_server, e03_pdfs.pages_pdf()) as client:
        blocks = client.post("/api/richtext/analyze", json={"page": 0}).json()["blocks"]
        line = blocks[0]["lines"][0]
        _add(client, x=line["rect"][2] + 6, y=line["rect"][1] - 1, text="Posé dessus", size=14)
        before = _state(client)
        block = next(b for b in client.post("/api/richtext/analyze", json={"page": 0}).json()["blocks"]
                     if "origine" in b["text"])
        r = client.post("/api/richtext/write", json={
            "page": 0, "lines": [ln["rect"] for ln in block["lines"]], "mode": "paragraphe",
            "revision": before[0], "passages": [_passage(block, "Réécrit")]})
        _refused(r)
        assert _state(client) == before


def test_ocr_fix_refused_on_a_text_of_the_editor_over_a_scan(make_server, monkeypatch):
    found = e05_pdfs.tessdata_dir()
    assert found is not None, "no tessdata folder with fra and eng above tests/"
    monkeypatch.setenv(ocr.ENV, str(found))
    with _client(make_server, e05_pdfs.gray_png_pdf()) as client:
        obj = _add(client, x=40, y=140, text="Tamponné", size=18)
        before = _state(client)
        r = client.post("/api/ocr/fix", json={"page": 0, "point": _centre(obj), "text": "Effacé",
                                              "revision": before[0]})
        _refused(r)
        assert _state(client) == before

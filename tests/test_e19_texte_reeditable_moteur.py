"""Step 19 engine and routes: the texts of the editor stay editable (recette 19).

Each test opens a PDF built by tests/fixtures/e03_pdfs.py (three pages: straight,
rotated by 90, rotated by 270), writes through app.engine.textlayer as the routes do,
and reads the result back from the open document or from the file written by
document.save. The forged keys are written with pymupdf in a copy of a saved file.
"""

from __future__ import annotations

import json

import httpx
import pymupdf
import pytest

from app.engine import document, overlay, pages, textlayer
from app.engine.document import DocumentError
from fixtures import e03_pdfs


def _open(data: bytes | None = None, name: str = "e19.pdf") -> None:
    document.close()
    document.open_bytes(data if data is not None else e03_pdfs.pages_pdf(), name=name)


def _body(page=0, x=120, y=200, text="Bonjour tout le monde", **extra):
    return {"page": page, "x": x, "y": y, "text": text, "font": "helv", "size": 16,
            "color": "#1e3c8c", **extra}


def _objects(page=None):
    with document.locked() as doc:
        return textlayer.objects(doc, page)


def _words(page_no: int) -> list:
    with document.locked() as doc:
        return [w[:5] for w in doc[page_no].get_text("words")]


def _word(page_no: int, word: str):
    found = [w for w in _words(page_no) if w[4] == word]
    assert found, (word, _words(page_no))
    return found[0]


def _saved_bytes(tmp_path, name="out.pdf") -> bytes:
    target = tmp_path / name
    document.save(str(target))
    return target.read_bytes()


# ---- creation, settings, history ------------------------------------------------------------

def test_add_makes_one_editable_object_with_its_settings():
    _open()
    made = textlayer.add(_body())
    objs = _objects()
    assert len(objs) == 1
    o = objs[0]
    assert o["editable"] and o["id"] == made["id"] and o["page"] == 0
    s = o["settings"]
    assert (s["text"], s["font"], s["size"], s["color"]) == ("Bonjour tout le monde", "helv", 16, "#1e3c8c")
    assert (s["x"], s["y"], s["bold"], s["align"], s["line_height"]) == (120, 200, False, "gauche", 1.0)
    assert made["info"]["undo_label"] == "Ajout de texte"
    assert _word(0, "Bonjour")
    r = pymupdf.Rect(o["rect"])
    word = pymupdf.Rect(_word(0, "Bonjour")[:4])  # line box of the word; rect is the ink
    assert r.contains((word.tl + word.br) / 2) and r.x0 - word.x0 < 1


@pytest.mark.parametrize("page_no", [0, 1, 2])
def test_same_place_as_the_old_route_within_half_a_point(page_no):
    """Same inputs to /api/overlay/text (overlay.insert_text) and to the new object."""
    _open()
    with document.locked() as doc:
        args = overlay.check_text(doc, page_no, 150, 300, "Repère", "helv", 20, "#000000")
    document.apply("add_text", lambda d: overlay.insert_text(d, **args), label="Ajout de texte")
    old = _word(page_no, "Repère")
    _open()
    textlayer.add(_body(page=page_no, x=150, y=300, text="Repère", size=20, color="#000000"))
    new = _word(page_no, "Repère")
    assert all(abs(a - b) <= 0.5 for a, b in zip(old[:4], new[:4])), (old, new)


def test_formatted_text_goes_through_the_writer_of_step_07():
    _open()
    textlayer.add(_body(text="Gras souligné", bold=True, underline=True, align="centre"))
    s = _objects()[0]["settings"]
    assert s["bold"] and s["underline"] and s["align"] == "centre"
    assert _word(0, "Gras")


def test_edit_move_delete_each_one_undoable_step_with_its_label():
    _open()
    first = textlayer.add(_body())["id"]
    edited = textlayer.edit({"page": 0, "id": first, "text": "Retouche faite", "size": 22})
    assert edited["info"]["undo_label"] == "Modification du texte"
    o = _objects()[0]
    assert o["settings"]["text"] == "Retouche faite" and o["settings"]["size"] == 22
    assert not [w for w in _words(0) if w[4] == "Bonjour"]
    moved = textlayer.move({"page": 0, "id": o["id"], "x": 300, "y": 500})
    assert moved["info"]["undo_label"] == "Déplacement du texte"
    o = _objects()[0]
    assert (o["settings"]["x"], o["settings"]["y"]) == (300, 500)
    assert abs(_word(0, "Retouche")[0] - 300) < 3
    gone = textlayer.delete({"page": 0, "id": o["id"]})
    assert gone["info"]["undo_label"] == "Suppression du texte"
    assert _objects() == [] and not [w for w in _words(0) if w[4] == "Retouche"]
    document.undo()
    assert _objects()[0]["settings"]["x"] == 300
    document.undo()
    assert _objects()[0]["settings"]["x"] == 120
    document.undo()
    assert _objects()[0]["settings"]["text"] == "Bonjour tout le monde"
    document.redo()
    assert _objects()[0]["settings"]["text"] == "Retouche faite"


def test_two_texts_are_independent():
    _open()
    a = textlayer.add(_body(text="Premier"))["id"]
    textlayer.add(_body(text="Second", y=400))
    textlayer.delete({"page": 0, "id": a})
    objs = _objects()
    assert [o["settings"]["text"] for o in objs] == ["Second"]
    assert _word(0, "Second") and not [w for w in _words(0) if w[4] == "Premier"]
    textlayer.edit({"page": 0, "id": objs[0]["id"], "color": "#ff0000"})
    assert [o["settings"]["color"] for o in _objects()] == ["#ff0000"]


def test_unknown_id_and_bad_settings_are_coded_errors_and_change_nothing():
    _open()
    ident = textlayer.add(_body())["id"]
    revision = document.info()["revision"]
    for call, body, code in [
        (textlayer.edit, {"page": 0, "id": "0" * 32, "text": "x"}, "textlayer_unknown"),
        (textlayer.delete, {"page": 1, "id": ident}, "textlayer_unknown"),
        (textlayer.move, {"page": 0, "id": "pas un id"}, "textlayer_unknown"),
        (textlayer.edit, {"page": 0, "id": ident, "size": -3}, None),
        (textlayer.edit, {"page": 0, "id": ident, "text": ""}, None),
        (textlayer.move, {"page": 0, "id": ident, "x": "a", "y": 1}, None),
        (textlayer.add, {"page": 9, "x": 1, "y": 1, "text": "x", "font": "helv", "size": 12,
                         "color": "#000000"}, "no_such_page"),
    ]:
        with pytest.raises(DocumentError) as err:
            call(body)
        if code:
            assert err.value.code == code
    assert document.info()["revision"] == revision
    assert _objects()[0]["settings"]["text"] == "Bonjour tout le monde"


def test_hidden_image_leaves_the_document_alone():
    _open()
    ident = textlayer.add(_body())["id"]
    revision = document.info()["revision"]
    out = textlayer.hidden_image({"page": 0, "id": ident, "zoom": 1.5})
    assert out["png"].startswith("data:image/png;base64,")
    assert document.info()["revision"] == revision and len(_objects()) == 1


# ---- page gestures ---------------------------------------------------------------------------

def test_text_follows_rotation_move_insert_delete_of_pages_and_their_undo():
    _open()
    ident = textlayer.add(_body(page=1, text="Suiveur"))["id"]
    pages.rotate([1], 90)
    o = _objects(1)[0]
    assert o["editable"] and o["id"] == ident and _word(1, "Suiveur")
    textlayer.edit({"page": 1, "id": ident, "text": "Suiveur tourné"})
    assert _objects(1)[0]["settings"]["text"] == "Suiveur tourné"
    pages.move([1], 0)
    assert _objects(0)[0]["settings"]["text"] == "Suiveur tourné"
    pages.insert([(e03_pdfs.pages_pdf(), "autre.pdf")], None, 0)
    assert document.info()["page_count"] == 6
    assert [o["page"] for o in _objects()] == [0]
    pages.delete([1, 2, 3])
    assert [o["page"] for o in _objects()] == [0]
    for _ in range(3):
        document.undo()
    o = _objects()[0]
    assert o["page"] == 1 and o["settings"]["text"] == "Suiveur tourné"
    textlayer.move({"page": 1, "id": o["id"], "x": 200, "y": 250})
    assert _objects(1)[0]["settings"]["x"] == 200


def test_a_page_inserted_twice_keeps_two_independent_objects(tmp_path):
    _open()
    textlayer.add(_body(text="Double"))
    data = _saved_bytes(tmp_path)
    _open(data)
    pages.insert([(data, "copie.pdf")], None, 0)
    objs = [o for o in _objects() if o["settings"] and o["settings"]["text"] == "Double"]
    assert sorted(o["page"] for o in objs) == [0, 1]
    second = next(o for o in objs if o["page"] == 1)
    textlayer.edit({"page": 1, "id": second["id"], "text": "Copie changée"})
    texts = {o["page"]: o["settings"]["text"] for o in _objects() if o["page"] in (0, 1)}
    assert texts == {0: "Double", 1: "Copie changée"}
    assert _word(0, "Double") and _word(1, "Copie")


# ---- save and reopen ---------------------------------------------------------------------

def test_saved_file_keeps_the_object_editable_and_plain_text_elsewhere(tmp_path):
    _open()
    textlayer.add(_body(page=2, text="Après enregistrement"))
    data = _saved_bytes(tmp_path)
    other = pymupdf.open(stream=data, filetype="pdf")
    assert "Après enregistrement" in other[2].get_text()
    other.close()
    _open(data)
    o = _objects()[0]
    assert o["editable"] and o["page"] == 2
    textlayer.edit({"page": 2, "id": o["id"], "text": "Rouvert puis modifié"})
    assert _objects()[0]["settings"]["text"] == "Rouvert puis modifié"


def _forge(data: bytes, value: str | None, contents: bytes | None = None) -> bytes:
    doc = pymupdf.open(stream=data, filetype="pdf")
    page = doc[0]
    (xref, name), = [(x, n) for x, n, r, _b in page.get_xobjects()
                     if r == 0 and doc.xref_get_key(x, textlayer.KEY)[0] != "null"]
    if value is None:
        doc.xref_set_key(xref, textlayer.KEY, "null")
    else:
        doc.xref_set_key(xref, textlayer.KEY, pymupdf.get_pdf_str(value))
    if contents is not None:
        page.clean_contents()
        doc.update_stream(page.get_contents()[0],
                          doc.xref_stream(page.get_contents()[0]) + contents.replace(b"NAME", name.encode()))
    out = doc.tobytes()
    doc.close()
    return out


def _key(data: bytes) -> dict:
    doc = pymupdf.open(stream=data, filetype="pdf")
    page = doc[0]
    raw = next(doc.xref_get_key(x, textlayer.KEY)[1] for x, _n, r, _b in page.get_xobjects()
               if r == 0 and doc.xref_get_key(x, textlayer.KEY)[0] == "string")
    doc.close()
    return json.loads(raw)


def _incoherent(k: dict, **change) -> str:
    return json.dumps({**k, **change})


@pytest.mark.parametrize("kind", ["absent", "unreadable", "too_long", "bad_size", "bad_fields",
                                  "bad_id", "rect_far", "called_twice"])
def test_forged_keys_never_break_open_render_nor_save(tmp_path, kind):
    _open()
    textlayer.add(_body(text="Forgé"))
    data = _saved_bytes(tmp_path)
    k = _key(data)
    value, contents = {
        "absent": (None, None),
        "unreadable": ("{pas du json", None),
        "too_long": (json.dumps({**k, "text": "x" * (textlayer.MAX_KEY + 10)}), None),
        "bad_size": (_incoherent(k, size=-4), None),
        "bad_fields": (_incoherent(k, extra=1), None),
        "bad_id": (_incoherent(k, id="../../etc"), None),
        "rect_far": (_incoherent(k, rect=[5000, 5000, 5100, 5100]), None),
        "called_twice": (json.dumps(k), b"\nq /NAME Do Q\n"),
    }[kind]
    if kind == "bad_fields":
        value = json.dumps({**k, "extra": 1})
    forged = _forge(data, value, contents)
    _open(forged)
    objs = _objects()
    assert all(not o["editable"] for o in objs) and all("settings" not in o for o in objs)
    assert document.render_png(0, 1.0)[:4] == b"\x89PNG"
    assert "Forgé" in pymupdf.open(stream=_saved_bytes(tmp_path, "again.pdf"), filetype="pdf")[0].get_text()
    with pytest.raises(DocumentError):
        textlayer.edit({"page": 0, "id": k["id"], "text": "y"})


def test_font_missing_at_reopen_is_named_and_the_default_proposed(tmp_path):
    _open()
    textlayer.add(_body(text="Police perdue"))
    data = _saved_bytes(tmp_path)
    k = _key(data)
    _open(_forge(data, _incoherent(k, font="win:police-absente-e19.ttf", font_name="Police Absente")))
    o = _objects()[0]
    assert o["editable"] and o["missing_font"] == "Police Absente"
    assert o["settings"]["font"] == "helv" and o["settings"]["text"] == "Police perdue"
    textlayer.edit({"page": 0, "id": o["id"], "text": "Police remplacée"})
    assert _objects()[0]["missing_font"] is None


# ---- routes ----------------------------------------------------------------------------------

def test_routes_need_the_token_answer_coded_errors_and_never_500(make_server):
    server = make_server()
    with httpx.Client(base_url=server.url, headers=server.headers()) as client:
        r = client.post("/api/document/open-file",
                        files={"file": ("p.pdf", e03_pdfs.pages_pdf(), "application/pdf")})
        assert r.status_code == 200
        r = client.post("/api/textlayer/add", json=_body())
        assert r.status_code == 200, r.text
        ident = r.json()["id"]
        listed = client.post("/api/textlayer/list", json={}).json()
        assert [o["id"] for o in listed["objects"]] == [ident] and "revision" in listed
        r = client.post("/api/textlayer/hidden", json={"page": 0, "id": ident, "zoom": 1})
        assert r.status_code == 200 and r.json()["png"].startswith("data:image/png")
        r = client.post("/api/textlayer/edit", json={"page": 0, "id": ident, "text": "Route"})
        assert r.status_code == 200
        ident = r.json()["id"]
        r = client.post("/api/textlayer/move", json={"page": 0, "id": ident, "x": 50, "y": 60})
        assert r.status_code == 200
        ident = r.json()["id"]
        for path, body in [("/api/textlayer/edit", {"page": 0, "id": "f" * 32, "text": "x"}),
                           ("/api/textlayer/delete", {"page": 0}),
                           ("/api/textlayer/add", [1, 2]),
                           ("/api/textlayer/add", {"page": 0}),
                           ("/api/textlayer/move", {"page": 0, "id": ident, "x": None, "y": 1}),
                           ("/api/textlayer/hidden", {"page": 0, "id": ident, "zoom": "z"}),
                           ("/api/textlayer/list", {"page": 77})]:
            r = client.post(path, json=body)
            assert 400 <= r.status_code < 500, (path, r.status_code, r.text)
            assert "error" in r.json(), r.text
        r = client.post("/api/textlayer/delete", json={"page": 0, "id": ident})
        assert r.status_code == 200 and r.json()["info"]["undo_label"] == "Suppression du texte"
        # the old route stays
        r = client.post("/api/overlay/text", json={"page": 0, "x": 100, "y": 100, "text": "x",
                                                   "font": "helv", "size": 12, "color": "#000000"})
        assert r.status_code == 200
    with httpx.Client(base_url=server.url) as client:
        for path in ("list", "add", "edit", "move", "delete", "hidden"):
            assert client.post(f"/api/textlayer/{path}", json={}).status_code == 403

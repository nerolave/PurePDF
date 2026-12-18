"""Step 27: what stays true of the texts of one formatting (recette 27, point 5).

These tests pass on the code before the step as after it: a key of version 1 is read,
checked, edited and moved as before, and a text of one formatting without bold, italic,
underline, alignment nor line height is written by the same route as step 03
(``overlay.insert_text``), its key of version 1 without the field ``runs``.
"""

from __future__ import annotations

import json

import pymupdf

from app.engine import document, overlay, richtext, textlayer
from fixtures import e03_pdfs

V1_FIELDS = {"v", "id", "text", "font", "font_name", "size", "color", "bold", "italic", "underline",
             "align", "line_height", "x", "y", "rotation", "rect"}


def _open(data: bytes | None = None) -> None:
    document.close()
    document.open_bytes(data if data is not None else e03_pdfs.pages_pdf(), name="e27v1.pdf")


def _objects():
    with document.locked() as doc:
        return textlayer.objects(doc, 0)


def _saved(tmp_path, name="out.pdf") -> bytes:
    target = tmp_path / name
    document.save(str(target))
    return target.read_bytes()


def _key(data: bytes) -> dict:
    doc = pymupdf.open(stream=data, filetype="pdf")
    raw = next(doc.xref_get_key(x, textlayer.KEY)[1] for x, _n, r, _b in doc[0].get_xobjects()
               if r == 0 and doc.xref_get_key(x, textlayer.KEY)[0] == "string")
    doc.close()
    return json.loads(raw)


def _spy(monkeypatch) -> dict:
    calls = {"insert_text": 0, "write_line": 0}
    insert_text, write_line = overlay.insert_text, richtext._write_line

    def counted_insert(*a, **k):
        calls["insert_text"] += 1
        return insert_text(*a, **k)

    def counted_line(*a, **k):
        calls["write_line"] += 1
        return write_line(*a, **k)
    monkeypatch.setattr(overlay, "insert_text", counted_insert)
    monkeypatch.setattr(richtext, "_write_line", counted_line)
    return calls


def _plain(**extra) -> dict:
    return {"page": 0, "x": 120, "y": 200, "text": "Bonjour\ntout le monde", "font": "helv", "size": 16,
            "color": "#1e3c8c", **extra}


def test_a_plain_text_is_written_by_the_route_of_step_03_with_a_key_of_version_1(tmp_path, monkeypatch):
    calls = _spy(monkeypatch)
    _open()
    textlayer.add(_plain())
    assert calls == {"insert_text": 1, "write_line": 0}
    k = _key(_saved(tmp_path))
    assert set(k) == V1_FIELDS and k["v"] == 1 and k["text"] == "Bonjour\ntout le monde"


def test_passages_of_one_formatting_are_written_as_a_plain_text(tmp_path, monkeypatch):
    calls = _spy(monkeypatch)
    _open()
    style = {"font": "helv", "size": 16, "color": "#1e3c8c", "bold": False, "italic": False, "underline": False}
    textlayer.add({**_plain(), "runs": [{"text": "Bonjour\ntout ", **style}, {"text": "le monde", **style}]})
    assert calls == {"insert_text": 1, "write_line": 0}
    k = _key(_saved(tmp_path))
    assert set(k) == V1_FIELDS and k["v"] == 1 and k["text"] == "Bonjour\ntout le monde"


def test_a_bold_text_of_one_formatting_keeps_a_key_of_version_1(tmp_path, monkeypatch):
    calls = _spy(monkeypatch)
    _open()
    textlayer.add(_plain(bold=True, align="centre"))
    assert calls["insert_text"] == 0 and calls["write_line"] == 2
    k = _key(_saved(tmp_path))
    assert set(k) == V1_FIELDS and k["v"] == 1 and (k["bold"], k["align"]) == (True, "centre")


def test_a_key_of_version_1_is_read_edited_and_moved_as_before(tmp_path):
    _open()
    textlayer.add(_plain(italic=True))
    data = _saved(tmp_path)
    k = _key(data)
    # the key exactly as step 19 wrote it, rewritten by hand
    written = {"v": 1, "id": k["id"], "text": "Bonjour\ntout le monde", "font": "helv", "font_name": "Helvetica",
               "size": 16, "color": "#1e3c8c", "bold": False, "italic": True, "underline": False,
               "align": "gauche", "line_height": 1.0, "x": 120, "y": 200, "rotation": 0, "rect": k["rect"]}
    doc = pymupdf.open(stream=data, filetype="pdf")
    xref = next(x for x, _n, r, _b in doc[0].get_xobjects() if r == 0
                and doc.xref_get_key(x, textlayer.KEY)[0] == "string")
    doc.xref_set_key(xref, textlayer.KEY, pymupdf.get_pdf_str(json.dumps(written)))
    _open(doc.tobytes())
    doc.close()
    o = _objects()[0]
    assert o["editable"] and o["missing_font"] is None
    s = o["settings"]
    assert {f: s[f] for f in ("text", "font", "font_name", "size", "color", "bold", "italic", "underline",
                              "align", "line_height", "x", "y", "rotation")} == \
        {f: written[f] for f in ("text", "font", "font_name", "size", "color", "bold", "italic", "underline",
                                 "align", "line_height", "x", "y", "rotation")}
    moved = textlayer.move({"page": 0, "id": o["id"], "x": 200, "y": 300})
    assert moved["info"]["undo_label"] == "Déplacement du texte"
    s = _objects()[0]["settings"]
    assert (s["x"], s["y"], s["italic"], s["text"]) == (200, 300, True, "Bonjour\ntout le monde")
    edited = textlayer.edit({"page": 0, "id": moved["id"], "text": "Changé"})
    assert edited["info"]["undo_label"] == "Modification du texte"
    s = _objects()[0]["settings"]
    assert (s["text"], s["italic"], s["x"]) == ("Changé", True, 200)
    k = _key(_saved(tmp_path, "again.pdf"))
    assert set(k) == V1_FIELDS and k["v"] == 1

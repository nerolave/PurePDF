"""Step 27 engine and routes: a text of the editor of several passages (recette 27, points 3 to 6).

Every test here is red on the code before the step (5527c78), where the field ``runs`` did
not exist. The texts are written through app.engine.textlayer as the routes do, read back by
``page.get_text("dict")``, the drawings of the page and ``textlayer.objects`` (the list of
/api/textlayer/list); the forged keys are written with pymupdf in a copy of a saved file.
"""

from __future__ import annotations

import json

import httpx
import pymupdf
import pytest

from app.engine import document, overlay, richtext, textlayer
from fixtures import e03_pdfs, e27_pdfs

# the bound of the passages (textlayer.MAX_RUNS), read so that the code before the step fails by
# an assertion rather than by a missing name
MAX_RUNS = getattr(textlayer, "MAX_RUNS", 500)
RED = (0.8, 0.0, 0.0)  # #cc0000, the colour of the underlined passage


def _open(data: bytes | None = None) -> None:
    document.close()
    document.open_bytes(data if data is not None else e03_pdfs.pages_pdf(), name="e27.pdf")


def _objects(page=None):
    with document.locked() as doc:
        return textlayer.objects(doc, page)


def _saved(tmp_path, name="out.pdf") -> bytes:
    target = tmp_path / name
    document.save(str(target))
    return target.read_bytes()


def _spans(page_no: int = 0) -> list:
    with document.locked() as doc:
        return [s for b in doc[page_no].get_text("dict")["blocks"] for ln in b.get("lines", [])
                for s in ln["spans"] if s["text"].strip()]


def _span(text: str) -> dict:
    found = [s for s in _spans() if text in s["text"]]
    assert len(found) == 1, (text, [s["text"] for s in _spans()])
    return found[0]


def _underlines(page_no: int = 0) -> list:
    with document.locked() as doc:
        return [pymupdf.Rect(d["rect"]) for d in doc[page_no].get_drawings()
                if d.get("color") and all(abs(a - b) < 0.01 for a, b in zip(d["color"], RED))]


def _expected_runs(passages: list) -> list:
    return [{"text": p["text"], "font": p["font"], "font_name": overlay.font_by_id(p["font"])["name"],
             "size": float(p["size"]), "color": p["color"], "bold": p["bold"], "italic": p["italic"],
             "underline": p["underline"]} for p in passages]


def _key(data: bytes) -> dict:
    doc = pymupdf.open(stream=data, filetype="pdf")
    raw = next(doc.xref_get_key(x, textlayer.KEY)[1] for x, _n, r, _b in doc[0].get_xobjects()
               if r == 0 and doc.xref_get_key(x, textlayer.KEY)[0] == "string")
    doc.close()
    return json.loads(raw)


def _forge(data: bytes, key: dict) -> bytes:
    doc = pymupdf.open(stream=data, filetype="pdf")
    (xref,), = [(x,) for x, _n, r, _b in doc[0].get_xobjects()
                if r == 0 and doc.xref_get_key(x, textlayer.KEY)[0] != "null"]
    doc.xref_set_key(xref, textlayer.KEY, pymupdf.get_pdf_str(json.dumps(key, ensure_ascii=False)))
    out = doc.tobytes()
    doc.close()
    return out


# ---- writing and reading back (points 3 and 4) -------------------------------------------------

def test_each_passage_is_written_with_its_own_formatting():
    font = e27_pdfs.installed_font()
    _open()
    textlayer.add(e27_pdfs.body(e27_pdfs.runs(font["id"])))
    plain, bold = _span("Bonjour"), _span("gras")
    assert (plain["font"], plain["size"], plain["color"]) == ("Helvetica", 14, 0x000000)
    assert not plain["flags"] & pymupdf.TEXT_FONT_BOLD and not plain["flags"] & pymupdf.TEXT_FONT_ITALIC
    assert bold["font"] == "Helvetica-Bold" and bold["flags"] & pymupdf.TEXT_FONT_BOLD and bold["size"] == 14
    et, under = _span("et"), _span("soulign")
    for s in (et, under):
        assert (s["font"], s["size"], s["color"]) == ("Times-Roman", 18, 0xCC0000), s
    installed = _span("orgie")
    family = font["family"].split()[0]
    assert family in installed["font"] and installed["flags"] & pymupdf.TEXT_FONT_ITALIC, installed
    assert (installed["size"], installed["color"]) == (12, 0x0000FF) and "€" in installed["text"]
    # the line break is kept: « souligné » starts a line below « et »
    assert under["origin"][1] > et["origin"][1] + 10 and abs(under["bbox"][0] - 100) < 2
    # an underline under each underlined word, under no other passage
    lines = _underlines()
    assert len(lines) == 2, lines
    for s in (et, under):
        box = pymupdf.Rect(s["bbox"])
        assert any(r.x0 <= box.x0 + 1 and r.x1 >= box.x0 + 5 and box.y0 < r.y0 <= box.y1 + 3 for r in lines), s
    for s in (plain, bold, installed):
        box = pymupdf.Rect(s["bbox"])
        assert not any(r.x0 < box.x1 and r.x1 > box.x0 and box.y0 < r.y0 <= box.y1 + 3 for r in lines), s


def test_the_list_gives_back_the_passages_and_so_does_a_saved_file(tmp_path):
    passages = e27_pdfs.runs()
    _open()
    made = textlayer.add(e27_pdfs.body(passages))
    o = _objects()[0]
    assert o["editable"] and o["id"] == made["id"]
    assert o["settings"]["runs"] == _expected_runs(passages)
    assert o["settings"]["text"] == "Bonjour gras et\nsouligné Géorgie €"
    assert made["info"]["undo_label"] == "Ajout de texte"
    _open(_saved(tmp_path))
    again = _objects()[0]
    assert again["editable"] and again["settings"] == o["settings"] and again["rect"] == o["rect"]
    assert _key(_saved(tmp_path, "again.pdf"))["v"] == 2


def test_a_text_of_version_1_is_listed_with_one_passage():
    _open()
    textlayer.add({"page": 0, "x": 120, "y": 200, "text": "Une seule\nforme", "font": "tiro", "size": 16,
                   "color": "#1E3C8C", "bold": True})
    s = _objects()[0]["settings"]
    assert s["runs"] == [{"text": "Une seule\nforme", "font": "tiro", "font_name": "Times", "size": 16.0,
                          "color": "#1e3c8c", "bold": True, "italic": False, "underline": False}]


def test_move_keeps_the_passages():
    passages = e27_pdfs.runs()
    _open()
    made = textlayer.add(e27_pdfs.body(passages))
    moved = textlayer.move({"page": 0, "id": made["id"], "x": 200, "y": 400})
    assert moved["info"]["undo_label"] == "Déplacement du texte"
    o = _objects()[0]
    assert (o["settings"]["x"], o["settings"]["y"]) == (200, 400)
    assert o["settings"]["runs"] == _expected_runs(passages)
    assert _span("gras")["flags"] & pymupdf.TEXT_FONT_BOLD and abs(_span("Bonjour")["bbox"][0] - 200) < 2


def test_edit_changes_one_passage_or_keeps_them_for_an_alignment():
    passages = e27_pdfs.runs()
    _open()
    ident = textlayer.add(e27_pdfs.body(passages))["id"]
    changed = [dict(p) for p in passages]
    changed[1]["italic"] = True
    made = textlayer.edit({**e27_pdfs.body(changed), "id": ident})
    assert made["info"]["undo_label"] == "Modification du texte"
    assert _objects()[0]["settings"]["runs"] == _expected_runs(changed)
    assert _span("gras")["font"] == "Helvetica-BoldOblique"
    # an alignment alone keeps the passages
    made = textlayer.edit({"page": 0, "id": made["id"], "align": "droite", "line_height": 1.5})
    s = _objects()[0]["settings"]
    assert (s["align"], s["line_height"]) == ("droite", 1.5) and s["runs"] == _expected_runs(changed)
    # a new text without passages gets one formatting, the old top one
    textlayer.edit({"page": 0, "id": made["id"], "text": "Tout simple"})
    s = _objects()[0]["settings"]
    assert s["runs"] == [{"text": "Tout simple", "font": "helv", "font_name": "Helvetica", "size": 14.0,
                          "color": "#000000", "bold": False, "italic": False, "underline": False}]


def test_the_largest_text_the_creation_accepts_reads_back_editable(tmp_path):
    """Point 7: MAX_RUNS passages, the longest font id and name of this PC, quotes everywhere."""
    letters = 'a"\\'
    candidates = [f for f in overlay.list_fonts() if not f["standard"] and not overlay.unsupported_chars(letters, f)]
    if not candidates:
        raise RuntimeError("no installed font writes the letters of the test")
    font = max(candidates, key=lambda f: len(f["id"]) + len(f["name"]))
    n = MAX_RUNS
    each = richtext.MAX_TEXT // n
    passages = [{"text": (letters * each)[:each - 1] + ("\n" if i % 8 == 7 else " "), "font": font["id"],
                 "size": 7.123456789012345, "color": "#123456", "bold": i % 2 == 1, "italic": False,
                 "underline": i % 3 == 0} for i in range(n)]
    body = e27_pdfs.body(passages, x=10, y=10)
    assert len(body["text"]) == richtext.MAX_TEXT
    _open()
    with pytest.raises(document.DocumentError) as refused:  # one passage more is refused
        textlayer.add({**body, "runs": passages + [dict(passages[1])],
                       "text": body["text"] + passages[1]["text"]})
    assert refused.value.code == "richtext_bad_request"
    textlayer.add(body)
    o = _objects()[0]
    assert o["editable"], o
    assert len(o["settings"]["runs"]) == n and o["settings"]["text"] == body["text"]
    _open(_saved(tmp_path))
    assert _objects()[0]["settings"] == o["settings"]
    assert len(json.dumps(_key(_saved(tmp_path, "again.pdf")), ensure_ascii=False)) <= textlayer.MAX_KEY


# ---- keys forged in a PDF and refused requests (point 6) -----------------------------------------

def _runs_key(tmp_path) -> tuple[bytes, dict]:
    _open()
    textlayer.add(e27_pdfs.body(e27_pdfs.runs("helv")[:3]))
    data = _saved(tmp_path)
    k = _key(data)
    assert k.get("v") == 2 and len(k.get("runs", [])) == 3, k  # the creation writes a key of version 2
    return data, k


def _with_run(k: dict, i: int, **change) -> dict:
    runs = [dict(p) for p in k["runs"]]
    runs[i].update(change)
    out = {**k, "runs": runs}
    if i == 0:
        out.update({f: v for f, v in change.items() if f in ("font", "size", "color", "bold")})
    return out


def _too_long(k: dict) -> dict:
    runs = [dict(p) for p in k["runs"]]
    runs[1]["text"] = "x" * richtext.MAX_TEXT
    return {**k, "runs": runs, "text": "".join(p["text"] for p in runs)}


def _too_many(k: dict) -> dict:
    a, b = dict(k["runs"][0]), dict(k["runs"][1])
    runs = [dict(a if i % 2 == 0 else b, text="a") for i in range(MAX_RUNS + 1)]
    return {**k, "runs": runs, "text": "a" * len(runs)}


FORGED = {
    "empty_passage": lambda k: {**_with_run(k, 1, text=""), "text": k["runs"][0]["text"] + k["runs"][2]["text"]},
    "too_many": _too_many,
    "unknown_font": lambda k: _with_run(k, 1, font="nope"),
    "document_font": lambda k: _with_run(k, 1, font="page:ArialMT"),
    "size_out": lambda k: _with_run(k, 1, size=500),
    "color_out": lambda k: _with_run(k, 1, color="red"),
    "too_long": _too_long,
    "concat_false": lambda k: {**k, "text": k["text"] + "!"},
    "extra_field": lambda k: _with_run(k, 1, extra=1),
    "missing_field": lambda k: {**k, "runs": [{f: v for f, v in p.items() if f != "underline"} for p in k["runs"]]},
    "extra_top_field": lambda k: {**k, "more": 1},
    "version_3": lambda k: {**k, "v": 3},
    "version_true": lambda k: {**k, "v": True},
    "size_string": lambda k: _with_run(k, 1, size="12"),
    "bold_string": lambda k: _with_run(k, 1, bold="yes"),
    "runs_object": lambda k: {**k, "runs": {"0": k["runs"][0]}},
    "runs_of_strings": lambda k: {**k, "runs": ["a", "b"]},
    "one_passage": lambda k: {**k, "runs": [dict(k["runs"][0], text=k["text"])], "bold": False},
    "same_style_neighbours": lambda k: _with_run(k, 1, bold=False),
    "top_not_first": lambda k: {**k, "size": 30},
    "font_name_number": lambda k: _with_run(k, 1, font_name=5),
    "letters_unwritable": lambda k: {**_with_run(k, 1, text="ж"),
                                     "text": k["runs"][0]["text"] + "ж" + k["runs"][2]["text"]},
}


@pytest.mark.parametrize("kind", sorted(FORGED))
def test_a_forged_key_of_passages_is_not_editable_and_breaks_nothing(tmp_path, kind):
    data, k = _runs_key(tmp_path)
    _open(data)
    assert _objects()[0]["editable"]  # the key as written reads editable
    _open(_forge(data, FORGED[kind](k)))
    objs = _objects()
    assert len(objs) == 1 and not objs[0]["editable"] and objs[0]["reason"].startswith("key_"), objs
    assert "settings" not in objs[0]
    assert document.render_png(0, 1.0)[:4] == b"\x89PNG"
    assert "Bonjour" in pymupdf.open(stream=_saved(tmp_path, "again.pdf"), filetype="pdf")[0].get_text()
    with pytest.raises(document.DocumentError):
        textlayer.move({"page": 0, "id": k["id"], "x": 10, "y": 10})


def test_a_missing_font_of_this_pc_in_a_passage_is_named_and_replaced(tmp_path):
    data, k = _runs_key(tmp_path)
    _open(_forge(data, _with_run(k, 2, font="win:police-absente-e27.ttf", font_name="Police Absente")))
    o = _objects()[0]
    assert o["editable"] and o["missing_font"] == "Police Absente", o
    run = o["settings"]["runs"][2]
    assert (run["font"], run["font_name"], run["text"]) == ("helv", "Police Absente", " et\nsouligné ")


def _bad(passages: list, **top) -> dict:
    return {**e27_pdfs.body(passages), **top}


def _refused_bodies() -> dict:
    good = e27_pdfs.runs("helv")[:3]

    def run(i, **change):
        out = [dict(p) for p in good]
        out[i].update(change)
        return out
    return {
        "document_font": (_bad(run(1, font="page:ArialMT")), "richtext_unknown_font"),
        "unknown_font": (_bad(run(1, font="win:nope.ttf")), "unknown_font"),
        "size_out": (_bad(run(1, size=200)), "size_out_of_range"),
        "color_out": (_bad(run(1, color="#12345")), "bad_color"),
        "empty_passage": (_bad(run(1, text="")), "richtext_bad_request"),
        "letters_unwritable": (_bad(run(1, text="gras €")), "unsupported_chars"),
        "concat_false": ({**_bad(good), "text": "autre chose"}, "richtext_bad_request"),
        "top_not_first": ({**_bad(good), "size": 20}, "richtext_bad_request"),
        "too_many": (_bad([dict(good[i % 2], text="a") for i in range(MAX_RUNS + 1)]),
                     "richtext_bad_request"),
        "too_long": (_bad(run(1, text="x" * richtext.MAX_TEXT)), "richtext_text_too_long"),
        "not_a_list": ({**_bad(good), "runs": {"a": 1}}, "richtext_bad_request"),
        "extra_field": (_bad(run(1, more=1)), "richtext_bad_request"),
    }


def test_add_and_edit_with_invalid_passages_are_refused_and_write_nothing(make_server):
    server = make_server()
    with httpx.Client(base_url=server.url, headers=server.headers()) as client:
        r = client.post("/api/document/open-file",
                        files={"file": ("p.pdf", e03_pdfs.pages_pdf(), "application/pdf")})
        assert r.status_code == 200
        r = client.post("/api/textlayer/add", json=e27_pdfs.body(e27_pdfs.runs("helv")[:3]))
        assert r.status_code == 200, r.text
        ident = r.json()["id"]
        before = client.post("/api/textlayer/list", json={}).json()
        wrong = []
        for name, (body, code) in _refused_bodies().items():
            for path, sent in (("/api/textlayer/add", body), ("/api/textlayer/edit", {**body, "id": ident})):
                r = client.post(path, json=sent)
                if r.status_code != 422 or r.json().get("error") != code:
                    wrong.append((name, path, r.status_code, r.text[:200]))
        after = client.post("/api/textlayer/list", json={}).json()
        assert wrong == []
        assert after == before

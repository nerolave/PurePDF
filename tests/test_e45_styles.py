"""Step 45, struck and highlighted text: engine and routes (recette 45, points 5 to 8, 10 and 11).

This file is the negative control of the step: on the code before it (91b7f71) a passage that
names ``strike`` or ``highlight`` is refused (« a passage has wrong fields »), so the writing
tests fail. Every PDF is written through app.engine as the routes do, saved, and read back from
the saved file with pymupdf: the drawings of the page (``get_drawings``), the order of what is
drawn (``get_bboxlog``), its pixels and its letters.
"""

from __future__ import annotations

import itertools
import json
from pathlib import Path

import httpx
import pymupdf
import pytest

from app.engine import document, richtext, textlayer
from fixtures import e07_pdfs, e45_pdfs

YELLOW = "#fff176"
GREEN = "#c5e1a5"
SIZE = 20
STYLE = {"font": "helv", "size": SIZE, "color": "#000000"}
ROOT = Path(__file__).resolve().parent.parent


# ---- helpers ----------------------------------------------------------------------------------

def _open(data: bytes) -> None:
    document.close()
    document.open_bytes(data, name="e45.pdf")


def _body(runs: list, x: float = 72, y: float = 100, **extra) -> dict:
    first = runs[0]
    top = {k: first.get(k) for k in ("font", "size", "color", "bold", "italic", "underline", "strike", "highlight")}
    return {"page": 0, "x": x, "y": y, "text": "".join(r["text"] for r in runs), **top, "runs": runs, **extra}


def _runs(**styled) -> list:
    """« Avant jaune milieu barré après », the words « jaune » and « barré » given ``styled``."""
    hl = styled.get("highlight", {"highlight": YELLOW})
    st = styled.get("strike", {"strike": True, "color": "#cc0000"})
    return [{"text": "Avant ", **STYLE}, {"text": "jaune", **STYLE, **hl}, {"text": " milieu ", **STYLE},
            {"text": "barré", **STYLE, **st}, {"text": " après", **STYLE}]


def _saved(tmp_path, name="out.pdf") -> pymupdf.Document:
    target = tmp_path / name
    document.save(str(target))
    return pymupdf.open(str(target))


def _letters(page: pymupdf.Page) -> list:
    """(character, bbox, origin) of every letter of the page, spaces left out."""
    out = []
    for b in page.get_text("rawdict")["blocks"]:
        for ln in b.get("lines", []):
            for sp in ln["spans"]:
                for ch in sp["chars"]:
                    if not ch["c"].isspace():
                        out.append((ch["c"], pymupdf.Rect(ch["bbox"]), pymupdf.Point(ch["origin"]), sp["size"]))
    return out


def _word(page: pymupdf.Page, word: str, nth: int = 0) -> list:
    """The letters of the ``nth`` occurrence of ``word`` on the page."""
    letters = _letters(page)
    text = "".join(c for c, *_ in letters)
    start = -1
    for _ in range(nth + 1):
        start = text.index(word, start + 1)
    return letters[start:start + len(word)]


def _rgb(hexa: str) -> tuple:
    return tuple(int(hexa[i:i + 2], 16) / 255 for i in (1, 3, 5))


def _near(a, b, tol=0.01) -> bool:
    return a is not None and all(abs(x - y) <= tol for x, y in zip(a, b))


def _fills(page: pymupdf.Page, color: str) -> list:
    return [pymupdf.Rect(d["rect"]) for d in page.get_drawings() if d["type"] == "f" and _near(d.get("fill"), _rgb(color))]


def _strokes(page: pymupdf.Page, color: str) -> list:
    return [d for d in page.get_drawings() if d["type"] == "s" and _near(d.get("color"), _rgb(color))]


def _centre(r: pymupdf.Rect) -> pymupdf.Point:
    return (r.tl + r.br) / 2


def _ink(box: pymupdf.Rect, origin: pymupdf.Point) -> pymupdf.Rect:
    """Where a letter of an upright line inks: its advance, from its baseline up to half its size
    (the box of rawdict spans the whole height of the font, into the next line)."""
    return pymupdf.Rect(box.x0 + 0.3, origin.y - 0.5 * SIZE, box.x1 - 0.3, origin.y)


def _pixel(page: pymupdf.Page, point: pymupdf.Point, zoom: float = 4) -> tuple:
    pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), alpha=False)
    x, y = int(point.x * zoom), int(point.y * zoom)
    return tuple(v / 255 for v in pix.pixel(x, y))


def _x_middle() -> float:
    return pymupdf.Font("helv").glyph_bbox(ord("x")).y1 / 2


def _objects():
    with document.locked() as doc:
        return textlayer.objects(doc, 0)


# ---- point 5: the fill behind the letters highlighted, the line through the letters struck ----

def test_the_fill_lies_behind_the_highlighted_letters_and_behind_no_other(tmp_path):
    _open(e45_pdfs.blank_pdf())
    textlayer.add(_body(_runs()))
    page = _saved(tmp_path)[0]
    fills = _fills(page, YELLOW)
    assert len(fills) == 1, page.get_drawings()
    fill = fills[0]
    for c, box, origin, size in _word(page, "jaune"):
        assert fill.contains(_centre(box)), (c, box, fill)
        # the line height: from 0.8 of the size above the baseline to 0.2 below
        assert abs(fill.y0 - (origin.y - 0.8 * size)) < 0.3 and abs(fill.y1 - (origin.y + 0.2 * size)) < 0.3
    for word in ("Avant", "milieu", "barré", "après"):
        for c, box, o, _s in _word(page, word):
            assert not fill.intersects(_ink(box, o)), (word, c, box, fill)
    # the pixels: yellow above the « u » of « jaune » (no ink there), white at the same height over « milieu »
    u = _word(page, "jaune")[2]
    m = _word(page, "milieu")[0]
    above = lambda letter: pymupdf.Point(_centre(letter[1]).x, letter[2].y - 0.7 * SIZE)
    assert _near(_pixel(page, above(u)), _rgb(YELLOW), 0.02), _pixel(page, above(u))
    assert _near(_pixel(page, above(m)), (1, 1, 1), 0.02), _pixel(page, above(m))


def test_the_fill_is_drawn_before_its_letters_and_the_text_stays_readable(tmp_path):
    _open(e45_pdfs.blank_pdf())
    textlayer.add(_body(_runs()))
    page = _saved(tmp_path)[0]
    fill = _fills(page, YELLOW)[0]
    log = page.get_bboxlog()
    at_fill = next(i for i, (kind, box) in enumerate(log) if "path" in kind and pymupdf.Rect(box) == fill)
    j = _word(page, "jaune")[0][1]
    at_letter = next(i for i, (kind, box) in enumerate(log) if "text" in kind and pymupdf.Rect(box).intersects(j))
    assert at_fill < at_letter, log
    # the text reads as before, and no annotation of the PDF (a highlight annotation) is used
    assert "Avant jaune milieu barré après" in page.get_text()
    assert list(page.annots()) == []


def test_the_strike_line_crosses_the_middle_of_the_x_height_in_the_colour_of_the_text(tmp_path):
    _open(e45_pdfs.blank_pdf())
    textlayer.add(_body(_runs()))
    page = _saved(tmp_path)[0]
    lines = _strokes(page, "#cc0000")
    assert len(lines) == 1, page.get_drawings()
    line = lines[0]
    r = pymupdf.Rect(line["rect"])
    letters = _word(page, "barré")
    origin = letters[0][2]
    assert abs(r.y0 - r.y1) < 0.01, r
    assert abs(r.y0 - (origin.y - _x_middle() * SIZE)) < 0.3, (r, origin)
    assert abs(r.x0 - letters[0][1].x0) < 1.5 and abs(r.x1 - letters[-1][1].x1) < 1.5, (r, letters)
    assert abs(line["width"] - max(0.4, 0.06 * SIZE)) < 0.01
    # nothing struck nor drawn over the other words
    others = [d for d in page.get_drawings() if not _near(d.get("fill"), _rgb(YELLOW))]
    assert len(others) == 1
    for word in ("Avant", "jaune", "milieu", "après"):
        for c, box, _o, _s in _word(page, word):
            assert not (r.x0 < box.x1 - 0.3 and r.x1 > box.x0 + 0.3), (word, c)


def test_a_passage_over_two_lines_gets_its_fill_and_its_line_on_each(tmp_path):
    _open(e45_pdfs.blank_pdf())
    runs = [{"text": "Début ", **STYLE},
            {"text": "deux mots\nsur la suite", **STYLE, "highlight": GREEN, "strike": True},
            {"text": " fin", **STYLE}]
    textlayer.add(_body(runs, line_height=1.2))
    page = _saved(tmp_path)[0]
    fills, lines = _fills(page, GREEN), _strokes(page, "#000000")
    assert len(fills) == 2 and len(lines) == 2, page.get_drawings()
    first, second = _word(page, "deux"), _word(page, "suite")
    for word, fill in ((first, fills[0]), (second, fills[1])):
        for c, box, origin, _s in word:
            assert fill.contains(_centre(box)), (c, fill)
    assert fills[0].y1 <= fills[1].y0 + 0.01
    for word, line in ((_word(page, "mots"), lines[0]), (second, lines[1])):
        y = pymupdf.Rect(line["rect"]).y0
        assert abs(y - (word[0][2].y - _x_middle() * SIZE)) < 0.3
    # « Début » and « fin » keep no fill, no line
    for word in ("Début", "fin"):
        for c, box, o, _s in _word(page, word):
            assert not any(f.intersects(_ink(box, o)) for f in fills), (word, c)


@pytest.mark.parametrize("rotation", [90, 180, 270])
def test_a_turned_page_gets_them_as_an_upright_page(tmp_path, rotation):
    _open(e45_pdfs.blank_pdf(rotation))
    with document.locked() as doc:
        # the case is laid at (72, 100) of the page as shown; the engine takes unrotated points
        anchor = pymupdf.Point(72, 100) * doc[0].derotation_matrix
    textlayer.add(_body(_runs(), x=anchor.x, y=anchor.y))
    page = _saved(tmp_path)[0]
    assert page.rotation == rotation
    # letters and drawings are read in points of the unrotated page, then seen as the page is shown
    m = page.rotation_matrix

    def shown(r):
        out = pymupdf.Rect(r) * m
        out.normalize()
        return out

    fill = shown(_fills(page, YELLOW)[0])
    jaune = [(c, shown(b), o * m) for c, b, o, _s in _word(page, "jaune")]
    for c, box, origin in jaune:
        assert fill.contains(_centre(box)), (c, box, fill)
        assert abs(fill.y0 - (origin.y - 0.8 * SIZE)) < 0.3 and abs(fill.y1 - (origin.y + 0.2 * SIZE)) < 0.3
    for c, box, origin, _s in _word(page, "milieu"):
        assert not fill.intersects(_ink(shown(box), origin * m)), (c, box, fill)
    line = shown(_strokes(page, "#cc0000")[0]["rect"])
    struck = [(shown(b), o * m) for _c, b, o, _s in _word(page, "barré")]
    assert abs(line.y0 - line.y1) < 0.01 and abs(line.y0 - (struck[0][1].y - _x_middle() * SIZE)) < 0.3, line
    assert abs(line.x0 - struck[0][0].x0) < 1.5 and abs(line.x1 - struck[-1][0].x1) < 1.5, (line, struck)
    # the pixels of the turned page as shown: yellow above the « u » of « jaune », white above « milieu »
    assert page.get_pixmap(alpha=False).width == (842 if rotation in (90, 270) else 595)
    u, mm = jaune[2], shown(_word(page, "milieu")[0][1])
    assert _near(_pixel(page, pymupdf.Point(_centre(u[1]).x, u[2].y - 0.7 * SIZE)), _rgb(YELLOW), 0.02)
    above_m = pymupdf.Point(_centre(mm).x, u[2].y - 0.7 * SIZE)
    assert _near(_pixel(page, above_m), (1, 1, 1), 0.02)


# ---- point 6: the text reads, selects and copies as before ----------------------------------------

def test_the_text_extracted_is_the_same_with_and_without_the_styles(tmp_path):
    out = []
    for runs in (_runs(), _runs(highlight={}, strike={"color": "#cc0000"})):
        _open(e45_pdfs.blank_pdf())
        textlayer.add(_body(runs))
        page = _saved(tmp_path, f"{len(out)}.pdf")[0]
        out.append((page.get_text(), [w[:5] for w in page.get_text("words")]))
    assert out[0] == out[1]
    assert "Avant jaune milieu barré après" in out[0][0]


# ---- point 7: a case reopened finds its styles; changed or removed, nothing is left -----------------

def test_a_text_reopened_keeps_its_styles_and_loses_them_without_trace(tmp_path):
    _open(e45_pdfs.blank_pdf())
    made = textlayer.add(_body(_runs()))
    _open(_saved(tmp_path).tobytes())
    o = _objects()[0]
    assert o["editable"] and o["id"] == made["id"]
    runs = o["settings"]["runs"]
    assert [r.get("highlight") for r in runs] == [None, YELLOW, None, None, None]
    assert [r.get("strike", False) for r in runs] == [False, False, False, True, False]
    # « jaune » goes green, « barré » loses its line
    changed = [dict(r) for r in runs]
    changed[1]["highlight"] = GREEN
    del changed[3]["strike"]
    textlayer.edit({**_body(changed), "id": o["id"]})
    page = _saved(tmp_path, "b.pdf")[0]
    assert _fills(page, YELLOW) == [] and len(_fills(page, GREEN)) == 1
    assert _strokes(page, "#cc0000") == []
    # every style removed: no fill nor line left, the drawing that of a text without them
    o = _objects()[0]
    plain = [{k: v for k, v in r.items() if k not in ("strike", "highlight")} for r in o["settings"]["runs"]]
    textlayer.edit({**_body(plain), "id": o["id"]})
    page = _saved(tmp_path, "c.pdf")[0]
    assert page.get_drawings() == []
    assert "strike" not in json.dumps(_objects()[0]["settings"])


def test_the_line_tool_leaves_no_fill_nor_strike_under_a_line_written_again():
    _open(e07_pdfs.CASES["rapport"]["build"]())
    with document.locked() as doc:
        before = len(doc[0].get_drawings())

    def line_of(text):
        a = richtext.analyze(0)
        for b in a["blocks"]:
            for ln in b["lines"]:
                if text in ln["text"]:
                    return ln
        raise AssertionError(text)

    ln = line_of("croissance")
    s = ln["spans"][0]
    p = {"text": "Ligne surlignée et barrée", "font": s["font_id"], "size": s["size"], "bold": False,
         "italic": False, "color": s["color"], "highlight": YELLOW, "strike": True}
    richtext.edit(0, [ln["rect"]], [p], revision=document.info()["revision"], mode="ligne")
    with document.locked() as doc:
        page = doc[0]
        assert len(_fills(page, YELLOW)) == 1 and len(page.get_drawings()) == before + 2
        assert "Ligne surlignée et barrée" in page.get_text()
    ln = line_of("Ligne surlignée")
    plain = {k: v for k, v in p.items() if k not in ("highlight", "strike")}
    richtext.edit(0, [ln["rect"]], [{**plain, "text": "Ligne simple"}], revision=document.info()["revision"],
                  mode="ligne")
    with document.locked() as doc:
        page = doc[0]
        assert _fills(page, YELLOW) == [] and len(page.get_drawings()) == before, page.get_drawings()
        assert "Ligne simple" in page.get_text()


# ---- point 8: undo and redo, to the pixel ------------------------------------------------------------

def test_undo_and_redo_give_back_the_page_before_and_after_to_the_pixel():
    _open(e45_pdfs.blank_pdf())

    def image():
        with document.locked() as doc:
            return doc[0].get_pixmap(matrix=pymupdf.Matrix(2, 2), alpha=False).samples

    empty = image()
    textlayer.add(_body(_runs()))
    written = image()
    assert written != empty
    document.undo()
    assert image() == empty
    document.redo()
    assert image() == written


# ---- point 10: an invalid input refused in French, never a 500 ------------------------------------

BAD = {
    "highlight_name": ({"highlight": "yellow"}, "richtext_bad_highlight"),
    "highlight_short": ({"highlight": "#fff"}, "richtext_bad_highlight"),
    "highlight_number": ({"highlight": 16776960}, "richtext_bad_highlight"),
    "highlight_true": ({"highlight": True}, "richtext_bad_highlight"),
    "strike_string": ({"strike": "true"}, "richtext_bad_request"),
    "strike_number": ({"strike": 1}, "richtext_bad_request"),
}


def _messages(name: str) -> str:
    return (ROOT / "app" / "static" / name).read_text(encoding="utf-8")


def test_invalid_styles_are_refused_by_both_routes_with_a_french_message(make_server):
    server = make_server()
    wrong = []
    with httpx.Client(base_url=server.url, headers=server.headers()) as client:
        r = client.post("/api/document/open-file", files={"file": ("p.pdf", e45_pdfs.blank_pdf(), "application/pdf")})
        assert r.status_code == 200, r.text
        r = client.post("/api/textlayer/add", json=_body(_runs()))
        assert r.status_code == 200, r.text
        ident = r.json()["id"]
        before = client.post("/api/textlayer/list", json={}).json()
        for name, (bad, code) in BAD.items():
            plain = [{"text": "Un texte", **STYLE, **bad}]
            two = [{"text": "Un ", **STYLE}, {"text": "texte", **STYLE, **bad}]
            bodies = {"top": {"page": 0, "x": 72, "y": 400, "text": "Un texte", **STYLE, **bad},
                      "one_run": _body(plain, y=400), "second_run": _body(two, y=400)}
            for kind, body in bodies.items():
                for path, sent in (("/api/textlayer/add", body), ("/api/textlayer/edit", {**body, "id": ident})):
                    r = client.post(path, json=sent)
                    if r.status_code != 422 or r.json().get("error") != code:
                        wrong.append((name, kind, path, r.status_code, r.text[:200]))
        after = client.post("/api/textlayer/list", json={}).json()
        # the line tool: /api/richtext/write
        r = client.post("/api/document/open-file", data={"discard": "true"},
                        files={"file": ("r.pdf", e07_pdfs.CASES["rapport"]["build"](), "application/pdf")})
        assert r.status_code == 200, r.text
        a = client.post("/api/richtext/analyze", json={"page": 0}).json()
        ln = next(ln for b in a["blocks"] for ln in b["lines"] if "croissance" in ln["text"])
        s = ln["spans"][0]
        for name, (bad, code) in BAD.items():
            p = {"text": "Ligne", "font": s["font_id"], "size": s["size"], "color": s["color"], **bad}
            for path, sent in (("/api/richtext/write", {"page": 0, "lines": [ln["rect"]], "passages": [p],
                                                        "mode": "ligne", "revision": a.get("revision", 0)}),
                               ("/api/richtext/insert", {"page": 0, "x": 72, "y": 600, "text": "Ligne",
                                                         "font": "helv", "size": 12, "color": "#000000", **bad})):
                r = client.post(path, json=sent)
                if r.status_code != 422 or r.json().get("error") != code:
                    wrong.append((name, path, r.status_code, r.text[:200]))
    assert wrong == []
    assert after == before
    # the French message of the new code, where the codes richtext_ are translated
    for name in ("richtext.js", "overlay.js"):
        text = _messages(name)
        assert "richtext_bad_highlight: \"Couleur de surlignage non reconnue" in text, name
        assert "richtext_bad_request: \"Cette modification n'a pas abouti. Réessayez.\"" in text, name


# ---- point 11: a text without the styles is written exactly as before ------------------------------

def _page_bytes(page_no: int = 0) -> list:
    with document.locked() as doc:
        page = doc[page_no]
        out = [doc.xref_stream(x) or b"" for x in page.get_contents()]
        for x, _name, ref, _b in page.get_xobjects():
            if ref == 0:
                out.append(doc.xref_stream(x) or b"")
                kind, raw = doc.xref_get_key(x, textlayer.KEY)
                out.append(raw.encode("utf-8") if kind == "string" else b"")
        return out


def _keys() -> list:
    with document.locked() as doc:
        page = doc[0]
        return [json.loads(doc.xref_get_key(x, textlayer.KEY)[1]) for x, _n, ref, _b in page.get_xobjects()
                if ref == 0 and doc.xref_get_key(x, textlayer.KEY)[0] == "string"]


PLAIN = {"font": "helv", "size": 14, "color": "#000000", "bold": False, "italic": False, "underline": False}
REF_RUNS = [{"text": "Bonjour ", **PLAIN}, {"text": "gras", **{**PLAIN, "bold": True}},
            {"text": " et\nsouligné", **{**PLAIN, "font": "tiro", "size": 18, "color": "#cc0000", "underline": True}}]
DEFAULTS = {"strike": False, "highlight": None}


def _with_defaults(body: dict) -> dict:
    out = {**body, **DEFAULTS}
    if "runs" in out:
        out["runs"] = [{**r, **DEFAULTS} for r in out["runs"]]
    return out


def _reference(case: str, defaults: bool) -> list:
    extra = DEFAULTS if defaults else {}
    if case.startswith("textlayer"):
        _open(e45_pdfs.blank_pdf())
        body = {"page": 0, "x": 100, "y": 150, "text": "Ancien texte", **PLAIN}
        if case == "textlayer_v1_formatted":
            body.update(text="Titre centré\nsouligné", bold=True, underline=True, align="centre")
        elif case == "textlayer_v2_runs":
            body.update(text="".join(r["text"] for r in REF_RUNS), runs=REF_RUNS)
        textlayer.add(_with_defaults(body) if defaults else body)
        keys = _keys()
        assert len(keys) == 1
        allowed = e45_pdfs.OLD_V1_FIELDS | ({"runs"} if "runs" in body else set())
        assert set(keys[0]) == allowed, keys[0]
        assert all(set(r) == e45_pdfs.OLD_RUN_FIELDS for r in keys[0].get("runs", []))
    elif case == "richtext_insert":
        _open(e45_pdfs.blank_pdf())
        richtext.insert(0, 80, 300, "Inséré\nsouligné", "helv", 12, "#000000", bold=True, underline=True, **extra)
    else:
        _open(e07_pdfs.CASES["rapport"]["build"]())
        a = richtext.analyze(0)
        blk = next(b for b in a["blocks"] if b["type"] == "paragraphe")
        mode = case.split("_")[1]
        lines = [blk["lines"][1]["rect"]] if mode == "ligne" else [ln["rect"] for ln in blk["lines"]]
        s = blk["spans"][0]
        p = {"text": "Texte réécrit en partie gras", "font": s["font_id"], "size": s["size"], "bold": False,
             "italic": False, "underline": True, "color": s["color"], **extra}
        richtext.edit(0, lines, [p, {**p, "text": " fin", "bold": True}], revision=document.info()["revision"],
                      mode=mode)
    return _page_bytes()


@pytest.mark.parametrize("case", ["textlayer_v1_plain", "textlayer_v1_formatted", "textlayer_v2_runs",
                                  "richtext_insert", "richtext_ligne", "richtext_paragraphe"])
def test_a_text_without_the_styles_writes_the_same_bytes_with_or_without_their_fields(monkeypatch, case):
    counter = itertools.count(1)
    monkeypatch.setattr(textlayer.secrets, "token_hex", lambda n=16: "%032x" % next(counter))
    without = _reference(case, defaults=False)
    counter = itertools.count(1)
    with_fields = _reference(case, defaults=True)
    assert without == with_fields


# ---- point 11: a key written before the step (versions 1 and 2) -------------------------------------

def test_keys_written_before_the_step_are_listed_edited_and_keep_their_drawing(tmp_path):
    _open(e45_pdfs.old_keys_pdf())
    objects = sorted(_objects(), key=lambda o: o["settings"]["y"] if o["settings"] else 0)
    assert [o["editable"] for o in objects] == [True, True], objects
    v1, v2 = objects
    assert v1["settings"]["text"] == e45_pdfs.OLD_V1_TEXT and v2["settings"]["text"] == e45_pdfs.OLD_V2_TEXT
    for o in (v1, v2):
        assert "strike" not in o["settings"] and "highlight" not in o["settings"]
        assert all(set(r) == e45_pdfs.OLD_RUN_FIELDS for r in o["settings"]["runs"])
    with document.locked() as doc:
        shown = doc[0].get_pixmap(matrix=pymupdf.Matrix(2, 2), alpha=False).samples
    # edited with what they hold (an alignment given again, the passages kept): the same drawing
    for o in (v1, v2):
        textlayer.edit({"page": 0, "id": o["id"], "align": "gauche"})
    with document.locked() as doc:
        assert doc[0].get_pixmap(matrix=pymupdf.Matrix(2, 2), alpha=False).samples == shown
    # and they take the new styles: version 1 highlighted, version 2 a passage struck
    v1, v2 = sorted(_objects(), key=lambda o: o["settings"]["y"])
    textlayer.edit({"page": 0, "id": v1["id"], "highlight": YELLOW})
    runs = [dict(r) for r in v2["settings"]["runs"]]
    runs[1]["strike"] = True
    textlayer.edit({**{k: v2["settings"][k] for k in ("font", "size", "color", "bold", "italic", "underline")},
                    "page": 0, "id": v2["id"], "text": v2["settings"]["text"], "runs": runs})
    page = _saved(tmp_path)[0]
    assert len(_fills(page, YELLOW)) == 1
    # « gras » struck in black, at the middle of its x-height; the underline of version 1 kept
    struck = [d for d in _strokes(page, "#000000")
              if abs(d["rect"].y0 - (_word(page, "gras")[0][2].y - _x_middle() * 14)) < 0.3]
    assert len(struck) == 1, page.get_drawings()
    v1, v2 = sorted(_objects(), key=lambda o: o["settings"]["y"])
    assert v1["settings"].get("highlight") == YELLOW
    assert [r.get("strike", False) for r in v2["settings"]["runs"]] == [False, True, False]

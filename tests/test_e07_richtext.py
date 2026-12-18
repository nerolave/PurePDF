"""Step 07, editing text as in a word processor: engine and API (recipe points 2 to 6,
12 to 21, 22 on the server side).

This file is the negative control of the step: it must fail when
app/engine/richtext.py and app/routes/richtext.py are removed (the import below and
the API tests then fail).
"""

from __future__ import annotations

import builtins
import os
import subprocess
import sys
import time

import httpx
import numpy as np
import pymupdf
import pytest

from app.engine import document, richtext
from app.engine.document import DocumentError
from fixtures import e07_pdfs


# ---- helpers ------------------------------------------------------------------------

def norm(s: str) -> str:
    return " ".join(s.replace("\xa0", " ").replace("\xad", "-").split())


def open_case(name: str) -> dict:
    document.open_bytes(e07_pdfs.CASES[name]["build"](), name=f"{name}.pdf")
    return richtext.analyze(0)


def block(analysis: dict, start: str) -> dict:
    return next(b for b in analysis["blocks"] if b["text"].startswith(start))


def passages(b: dict, **changes) -> list:
    out = []
    for s in b["spans"]:
        p = {k: s[k] for k in ("text", "size", "bold", "italic", "color")}
        p["font"] = s["font_id"]
        p.update(changes)
        out.append(p)
    return out


def plain(b: dict, text: str, **changes) -> list:
    p = passages(b)[0]
    p["text"] = text
    p.update(changes)
    return [p]


def rects(b: dict) -> list:
    return [ln["rect"] for ln in b["lines"]]


def edit(b: dict, new: list, **kw) -> dict:
    kw.setdefault("revision", document.info()["revision"])
    return richtext.edit(0, rects(b), new, **kw)


def page_spans(page_no: int = 0) -> list:
    out = []
    with document.locked() as doc:
        for blk in doc[page_no].get_text("dict")["blocks"]:
            for line in blk.get("lines", []):
                for span in line["spans"]:
                    out.append(dict(span, dir=tuple(line["dir"])))
    return out


def spans_with(text: str) -> list:
    return [s for s in page_spans() if text in s["text"].replace("\xa0", " ")]


def words(clip=None) -> list:
    with document.locked() as doc:
        return [(w[4], pymupdf.Rect(w[:4])) for w in doc[0].get_text("words", clip=clip)]


def lines_of(text_start: str) -> list:
    """(rect, baseline y, text) of the MuPDF lines of the block whose text starts so."""
    b = block(richtext.analyze(0), text_start)
    return [(pymupdf.Rect(ln["rect"]), ln["baseline"], ln["text"]) for ln in b["lines"]]


def render(clip=None, zoom: float = 2.0) -> np.ndarray:
    with document.locked() as doc:
        pix = doc[0].get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), clip=clip, alpha=False)
    return np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, pix.n)


def drawings() -> list:
    with document.locked() as doc:
        return [(tuple(round(v, 2) for v in d["rect"]), d.get("fill"), d.get("color")) for d in doc[0].get_drawings()]


def images() -> list:
    with document.locked() as doc:
        return [tuple(round(v, 2) for v in i["bbox"]) for i in doc[0].get_image_info()]


# ---- point 2, 3: blocks, types, spans -----------------------------------------------------

def test_report_blocks_in_reading_order_with_types_rects_lines_spans():
    a = open_case("rapport")
    assert [(b["type"], b["text"]) for b in a["blocks"]] == [
        (k, norm(t)) for k, t in e07_pdfs.REPORT_BLOCKS]
    title = a["blocks"][0]
    assert title["spans"] == [{"text": "Rapport annuel", "font": "Arial-BoldMT", "font_id": "page:Arial-BoldMT",
                               "partial": False, "size": 24.0, "bold": True, "italic": False,
                               "color": "#1a3399"}]
    para = a["blocks"][2]
    assert len(para["lines"]) == 3 and para["line_height"] == pytest.approx(1.2, abs=0.01)
    assert [ln["text"] for ln in para["lines"]] == e07_pdfs.PARA1
    assert para["rect"][0] == pytest.approx(72, abs=0.1)
    assert para["align"] in ("gauche", "justifie")
    for b in a["blocks"]:
        r = pymupdf.Rect(b["rect"])
        for ln in b["lines"]:
            assert r.contains(pymupdf.Rect(ln["rect"]))
    # the font list of the page, for the Police control
    assert {f["name"] for f in a["fonts"]} >= {"Arial-BoldMT", "TimesNewRomanPSMT"}


def test_mixed_paragraph_spans_exact():
    a = open_case("rapport")
    mixed = a["blocks"][3]
    first = [(s["text"], s["bold"], s["italic"], s["color"]) for s in mixed["lines"][0]["spans"]]
    want = [(t, k == "TB", k == "TI", "#%02x%02x%02x" % tuple(round(v * 255) for v in c))
            for t, k, c in e07_pdfs.MIXED]
    merged = []
    for item in want:  # adjacent pieces of one style read as one span
        if merged and merged[-1][1:] == item[1:]:
            merged[-1] = (merged[-1][0] + item[0],) + item[1:]
        else:
            merged.append(item)
    assert first == merged
    assert all(s["size"] == 11.0 for s in mixed["spans"])


# ---- point 4: columns ---------------------------------------------------------------------

def test_two_columns_left_then_right_no_block_mixes():
    a = open_case("colonnes")
    assert [b["text"] for b in a["blocks"]] == [norm(t) for _k, t in e07_pdfs.COLUMNS_BLOCKS]
    for b in a["blocks"]:
        xs = {round(ln["rect"][0]) for ln in b["lines"]}
        assert xs <= {60} or xs <= {320}


# ---- point 5: alignment and line height ------------------------------------------------------

def test_alignments_and_line_height():
    a = open_case("alignes")
    assert [b["align"] for b in a["blocks"]] == ["centre", "droite", "justifie"]
    assert all(b["line_height"] == pytest.approx(1.5, abs=0.05) for b in a["blocks"])
    r = open_case("rapport")
    assert all(b["align"] in ("gauche", "justifie") for b in r["blocks"])


# ---- point 6: no subprocess, no OCR, fast -----------------------------------------------------

def test_analysis_runs_no_process_no_layout_package_and_is_fast(monkeypatch):
    def refuse(*_a, **_k):
        raise AssertionError("a process was started")

    monkeypatch.setattr(subprocess, "Popen", refuse)
    monkeypatch.setattr(os, "system", refuse)
    for name in ("pymupdf4llm", "pymupdf_layout", "onnxruntime"):
        monkeypatch.setitem(sys.modules, name, None)
    monkeypatch.setattr(pymupdf, "get_tessdata", refuse, raising=False)
    for name in e07_pdfs.CASES:
        document.close()
        document.open_bytes(e07_pdfs.CASES[name]["build"](), name=f"{name}.pdf")
        t = time.perf_counter()
        a = richtext.analyze(0)
        assert time.perf_counter() - t < 2.0
        assert [(b["type"], b["text"]) for b in a["blocks"]] == [
            (k, norm(t)) for k, t in e07_pdfs.CASES[name]["blocks"]]


# ---- point 12: old text gone, new text read back --------------------------------------------

def test_replace_paragraph_old_words_gone_new_read_back_same_rank():
    a = open_case("rapport")
    b = a["blocks"][2]
    old_rect = pymupdf.Rect(b["rect"])
    before = norm(" ".join(w for w, _r in words()))
    new = b["text"].replace("efficace", "efficiente")
    r = edit(b, plain(b, new))
    assert r["info"]["modified"] and r["block"] == 2
    inside = [w for w, _r in words(old_rect)]
    assert "efficace" not in inside
    after = norm(" ".join(w for w, _r in words()))
    assert after.count("efficace") == before.count("efficace") - 1
    assert after.count("efficiente") == 1
    again = richtext.analyze(0)
    assert again["blocks"][2]["text"] == new
    assert len(again["blocks"]) == len(a["blocks"])


# ---- point 13: formatting written exactly ------------------------------------------------------

def test_font_size_style_colour_and_underline():
    a = open_case("rapport")
    b = a["blocks"][2]
    new = plain(b, "Un ") + plain(b, "mot gras", bold=True, underline=True, color="#cc1a1a") + \
        plain(b, " puis ") + plain(b, "penché", italic=True, size=13.5)
    edit(b, new)
    s = spans_with("mot gras")[0]
    assert (s["font"], round(s["size"], 1), "#%06x" % s["color"]) == ("TimesNewRomanPS-BoldMT", 11.0, "#cc1a1a")
    assert s["flags"] & 16
    s = spans_with("penché")[0]
    assert s["font"] == "TimesNewRomanPS-ItalicMT" and round(s["size"], 1) == 13.5 and s["flags"] & 2
    # underline: a stroke of the colour of the text, as wide as the passage (1 pt)
    lines = [d for d in page_drawings_raw() if d["color"] and round(d["color"][0], 2) == 0.8]
    assert len(lines) == 1
    with document.locked() as doc:
        text_rect = doc[0].search_for("mot gras")[0]
    assert lines[0]["rect"].x0 == pytest.approx(text_rect.x0, abs=1)
    assert lines[0]["rect"].x1 == pytest.approx(text_rect.x1, abs=1)


def page_drawings_raw() -> list:
    with document.locked() as doc:
        return doc[0].get_drawings()


@pytest.mark.parametrize("align", ["centre", "droite", "justifie"])
def test_alignment_written(align):
    a = open_case("alignes")
    b = a["blocks"][2]  # the justified block: 300 pt wide, left edge 72
    text = ("Un texte neuf assez long pour tenir sur plusieurs lignes du bloc afin que chaque "
            "alignement se mesure ligne par ligne sans ambiguïté aucune.")
    edit(b, plain(b, text), align=align, line_height=1.5)
    lines = lines_of("Un texte neuf")
    assert len(lines) >= 3
    left, right = 72.0, 372.0
    for i, (r, _base, _t) in enumerate(lines):
        if align == "centre":
            assert (r.x0 + r.x1) / 2 == pytest.approx((left + right) / 2, abs=1)
        elif align == "droite":
            assert r.x1 == pytest.approx(right, abs=1)
        elif i < len(lines) - 1:
            assert r.x0 == pytest.approx(left, abs=1) and r.x1 == pytest.approx(right, abs=1)
    for (_r, b0, _t), (_r2, b1, _t2) in zip(lines, lines[1:]):
        assert b1 - b0 == pytest.approx(1.5 * 11, abs=0.5)


# ---- point 14: original font, or a Windows font of the family, reported ---------------------------

def test_original_font_kept_without_warning():
    a = open_case("partielle")
    b = a["blocks"][0]
    r = edit(b, plain(b, "Paragraphe réduit, lettres employées."))
    assert r["substitutions"] == []
    assert spans_with("Paragraphe")[0]["font"].endswith("Arial Regular") or \
        "Arial" in spans_with("Paragraphe")[0]["font"]


def test_missing_variant_uses_windows_font_of_family_and_names_it():
    a = open_case("partielle")
    b = a["blocks"][0]
    r = edit(b, plain(b, "Texte gras", bold=True))
    assert r["substitutions"] == [{"original": "Arial Regular", "font": "Arial gras"}]
    s = spans_with("Texte gras")[0]
    assert s["flags"] & 16 and "Arial" in s["font"]


def test_variant_taken_from_a_page_span_of_the_family():
    a = open_case("rapport")
    b = a["blocks"][2]  # Times regular; Times bold exists on the page
    r = edit(b, plain(b, "Gras de la page", bold=True))
    assert r["substitutions"] == []
    assert spans_with("Gras de la page")[0]["font"] == "TimesNewRomanPS-BoldMT"


# ---- point 15: size kept, growth, reduction, refusal ------------------------------------------------

def test_shorter_text_keeps_left_top_and_width():
    a = open_case("rapport")
    b = a["blocks"][2]
    old = pymupdf.Rect(b["rect"])
    first_base = b["lines"][0]["baseline"]
    edit(b, plain(b, b["text"]))
    lines = lines_of("Cette année")
    assert lines[0][0].x0 == pytest.approx(old.x0, abs=0.5)
    assert lines[0][1] == pytest.approx(first_base, abs=0.5)
    assert max(r.x1 for r, _b, _t in lines) <= old.x1 + 0.5


def test_longer_text_grows_over_empty_band_else_is_reduced_else_refused():
    a = open_case("alignes")
    b = a["blocks"][2]  # last block of the page: empty band under it
    r = edit(b, plain(b, b["text"] + " " + b["text"]), line_height=1.5)
    assert r["grown"] and not r["reduced"]
    document.close()
    a = open_case("rapport")
    p3 = a["blocks"][7]  # a rule 4 pt under it
    rule = e07_pdfs.REPORT["rule"]
    before = drawings(), images()
    r = edit(p3, plain(p3, p3["text"] + " " + p3["text"]))
    assert r["reduced"] and 0.5 <= r["factor"] < 1
    assert (drawings(), images()) == before
    assert max(rr.y1 for rr, _b, _t in lines_of("Ce troisième")) < rule
    rev = document.info()["revision"]
    p3 = richtext.analyze(0)["blocks"][7]
    with pytest.raises(DocumentError) as e:
        edit(p3, plain(p3, (p3["text"] + " ") * 8))
    assert e.value.code == "richtext_too_long"
    assert document.info()["revision"] == rev


# ---- point 16: nothing else moves ---------------------------------------------------------------

def test_neighbours_drawings_images_and_pixels_outside_unchanged():
    a = open_case("rapport")
    b = a["blocks"][2]
    others = [(w, r) for w, r in words() if not r.intersects(pymupdf.Rect(b["rect"]))]
    before_draw, before_img = drawings(), images()
    with document.locked() as doc:
        n_annots = len(list(doc[0].annots()))
    img0 = render()
    edit(b, plain(b, "Un nouveau paragraphe plus court que l'ancien."))
    after = words()
    for w, r in others:
        assert any(w == w2 and all(abs(x - y) <= 0.1 for x, y in zip(r, r2)) for w2, r2 in after), w
    assert drawings() == before_draw and images() == before_img
    with document.locked() as doc:
        assert len(list(doc[0].annots())) == n_annots
    img1 = render()
    union = pymupdf.Rect(b["rect"]) | pymupdf.Rect(lines_of("Un nouveau")[0][0])
    z = (union + (-2, -2, 2, 2)) * 2
    mask = np.ones(img0.shape[:2], bool)
    mask[max(0, int(z.y0)):int(z.y1) + 1, max(0, int(z.x0)):int(z.x1) + 1] = False
    assert (img0[mask] == img1[mask]).all()


# ---- point 17: line mode ------------------------------------------------------------------------

def test_line_mode_changes_only_that_line():
    a = open_case("rapport")
    b = a["blocks"][2]
    ln = b["lines"][1]
    r = richtext.edit(0, [ln["rect"]], plain(b, "ligne remplacée seule"), revision=a["revision"],
                      mode="ligne")
    assert r["info"]["undo_label"] == "Modification de la ligne"
    lines = lines_of("Cette année")
    assert [t for _r, _b, t in lines] == [e07_pdfs.PARA1[0], "ligne remplacée seule", e07_pdfs.PARA1[2]]
    assert lines[1][1] == pytest.approx(ln["baseline"], abs=0.5)


# ---- point 18: rotated page -----------------------------------------------------------------------

def test_rotated_page_block_edited_in_its_direction():
    a = open_case("tournee")
    b = a["blocks"][1]
    with document.locked() as doc:
        shown = doc[0].rect
    d = pymupdf.Rect(b["display_rect"])
    assert d.x0 >= 0 and d.x1 <= shown.x1 and d.width > d.height  # reads across the displayed page
    edit(b, plain(b, "Texte neuf sur la page tournée, écrit à l'endroit."))
    s = spans_with("Texte neuf")
    assert s and all(sp["dir"] == (0.0, -1.0) for sp in s)
    again = richtext.analyze(0)
    assert again["blocks"][1]["text"] == "Texte neuf sur la page tournée, écrit à l'endroit."
    assert again["blocks"][1]["rect"][0] == pytest.approx(b["rect"][0], abs=0.5)


# ---- point 19: refusals --------------------------------------------------------------------------

def test_scan_block_refused():
    a = open_case("scan")
    b = a["blocks"][0]
    with pytest.raises(DocumentError) as e:
        edit(b, plain(b, "x"))
    assert e.value.code == "richtext_scan_block" and e.value.status == 409
    assert not document.info()["modified"]


def test_pending_redaction_and_stale_revision_refused():
    a = open_case("rapport")
    b = a["blocks"][2]
    with pytest.raises(DocumentError) as e:
        edit(b, plain(b, "x"), revision=a["revision"] - 1 if a["revision"] else 99999)
    assert e.value.code == "richtext_stale" and e.value.status == 409

    def mark(doc):
        doc[0].add_redact_annot(pymupdf.Rect(400, 700, 450, 720))

    document.apply("mark", mark, label="test")
    rev = document.info()["revision"]
    with pytest.raises(DocumentError) as e:
        edit(b, plain(b, "x"))
    assert e.value.code == "richtext_pending_redaction"
    assert document.info()["revision"] == rev


# ---- point 20, 21: history and save ----------------------------------------------------------------

def test_undo_restores_exactly_redo_redoes_and_save_as_keeps_it(tmp_path):
    a = open_case("rapport")
    b = a["blocks"][3]
    before = words()
    r = edit(b, plain(b, "Paragraphe neuf.", underline=True))
    assert r["info"]["undo_label"] == "Modification du paragraphe"
    after = words()
    document.undo()
    assert words() == before
    document.redo()
    assert words() == after
    out = tmp_path / "copie.pdf"
    document.save(str(out))
    document.close()
    document.open_path(str(out))
    again = richtext.analyze(0)
    assert again["blocks"][3]["text"] == "Paragraphe neuf."
    s = spans_with("Paragraphe neuf")[0]
    assert s["font"] == "TimesNewRomanPSMT" and round(s["size"], 1) == 11.0
    assert "Ce paragraphe mêle" not in norm(" ".join(w for w, _r in words()))


# ---- API: routes, bounds, no 500 ---------------------------------------------------------------------

@pytest.fixture
def api(make_server):
    server = make_server()

    def call(path, body=None, content=None):
        if content is not None:
            return httpx.post(f"{server.url}{path}", content=content, timeout=30,
                              headers={**server.headers(), "Content-Type": "application/json"})
        return httpx.post(f"{server.url}{path}", json=body, headers=server.headers(), timeout=30)

    return call


def test_api_analyze_write_insert(api):
    open_case("rapport")
    r = api("/api/richtext/analyze", {"page": 0})
    assert r.status_code == 200
    a = r.json()
    b = a["blocks"][2]
    r = api("/api/richtext/write", {"page": 0, "revision": a["revision"], "mode": "paragraphe",
                                    "lines": rects(b), "passages": plain(b, "Écrit par la route."),
                                    "align": "gauche", "line_height": 1.2})
    assert r.status_code == 200, r.text
    assert r.json()["info"]["undo_label"] == "Modification du paragraphe"
    r = api("/api/richtext/write", {"page": 0, "revision": a["revision"], "mode": "paragraphe",
                                    "lines": rects(b), "passages": plain(b, "x")})
    assert r.status_code == 409 and r.json()["error"] == "richtext_stale"
    r = api("/api/richtext/insert", {"page": 0, "x": 72, "y": 600, "text": "Ajout gras\nsur deux lignes",
                                     "font": "helv", "size": 14, "color": "#000000", "bold": True,
                                     "underline": True, "align": "centre", "line_height": 1.5})
    assert r.status_code == 200, r.text
    assert r.json()["info"]["undo_label"] == "Ajout de texte"
    s = spans_with("Ajout gras")[0]
    assert s["font"] == "Helvetica-Bold" and round(s["size"], 1) == 14.0
    base = [sp["origin"][1] for sp in page_spans() if sp["text"] in ("Ajout gras", "sur deux lignes")]
    assert base[1] - base[0] == pytest.approx(21, abs=0.5)


def _good(b):
    return {"page": 0, "revision": document.info()["revision"], "lines": rects(b),
            "passages": plain(b, "x")}


BAD = [
    ("page", "0"), ("page", None), ("page", True), ("page", 5), ("page", 1e300), ("page", [0]),
    ("revision", "1"), ("revision", None), ("revision", {}),
    ("lines", None), ("lines", []), ("lines", [[1, 2, 3]]), ("lines", [["a", 2, 3, 4]]), ("lines", "x"),
    ("lines", [[1e308, 0, 1, 1]]), ("lines", [[10 ** 30, 0, 1, 1]]),
    ("passages", None), ("passages", []), ("passages", "x"), ("passages", [1]), ("passages", {}),
    ("mode", "mot"), ("mode", 3), ("align", "milieu"), ("align", 1), ("line_height", "1"),
    ("line_height", 99), ("line_height", True),
]


@pytest.mark.parametrize("key,value", BAD, ids=[f"{k}-{i}" for i, (k, _v) in enumerate(BAD)])
def test_api_bad_values_get_a_coded_422_or_409_never_500(api, key, value):
    a = open_case("rapport")
    body = _good(a["blocks"][2])
    body[key] = value
    r = api("/api/richtext/write", body)
    assert r.status_code in (409, 422), r.text
    assert r.json()["error"].startswith("richtext_")
    assert not document.info()["modified"]


PASSAGE_BAD = [
    ("text", None), ("text", 3), ("text", "a\x00b"), ("text", "x" * 5001), ("text", "   "),
    ("font", "nope"), ("font", None), ("font", 1), ("font", "page:Nope"),
    ("size", 1), ("size", 145), ("size", "12"), ("size", None), ("size", True), ("size", 10 ** 400),
    ("color", "red"), ("color", "#12345"), ("color", None), ("color", 0xff0000),
    ("bold", "yes"), ("italic", 1), ("underline", []),
]


@pytest.mark.parametrize("key,value", PASSAGE_BAD, ids=[f"{k}-{i}" for i, (k, _v) in enumerate(PASSAGE_BAD)])
def test_api_bad_passage_refused(api, key, value):
    a = open_case("rapport")
    body = _good(a["blocks"][2])
    body["passages"][0][key] = value
    content = None
    if key == "size" and isinstance(value, int) and value > 10 ** 300:
        import json
        body["passages"][0]["size"] = 1
        content = json.dumps(body).replace('"size": 1', '"size": 1' + "0" * 400).encode()
    r = api("/api/richtext/write", body, content=content)
    assert r.status_code == 422, r.text
    assert r.json()["error"].startswith("richtext_")


def test_api_body_not_object_and_lone_surrogate(api):
    open_case("rapport")
    for content in (b"[1,2]", b"null", b"\"x\"", b"{\"page\": 0, \"text\": \"\\ud800\"}"):
        for path in ("/api/richtext/analyze", "/api/richtext/write", "/api/richtext/insert"):
            r = api(path, content=content)
            assert r.status_code == 422, (path, content, r.text)
            assert r.json()["error"].startswith("richtext_")


def test_engine_makes_no_network_call(monkeypatch):
    import socket

    def refuse(*_a, **_k):
        raise AssertionError("network")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    a = open_case("rapport")
    b = a["blocks"][2]
    edit(b, plain(b, "Sans réseau."))
    source = open(richtext.__file__, encoding="utf-8").read()
    for banned in ("subprocess", "socket", "urllib", "http", "get_tessdata", "pymupdf4llm", "insert_htmlbox"):
        assert f"import {banned}" not in source and f"{banned}." not in source, banned

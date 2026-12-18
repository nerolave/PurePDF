"""Step 04, text correction: engine and API (recipe points 1, 2, 6 to 17).

This file is the negative control of the step: it must fail when
app/engine/textedit.py and app/engine/fonts.py are removed.
"""

from __future__ import annotations

import inspect
import math
import re
from pathlib import Path

import httpx
import numpy as np
import pymupdf
import pytest

from app.engine import document, fonts, textedit
from app.engine.document import DocumentError
from fixtures import e04_pdfs

ROOT = Path(__file__).resolve().parents[1]
NEW = "Avoir"


# ---- helpers ------------------------------------------------------------------

def open_case(name: str):
    build, word, page_no = e04_pdfs.CASES[name]
    document.open_bytes(build(), name=f"{name}.pdf")
    return word, page_no


def word_rect(word: str, page_no: int = 0, nth: int = 0) -> pymupdf.Rect:
    with document.locked() as doc:
        hits = [w for w in doc[page_no].get_text("words") if w[4] == word]
    return pymupdf.Rect(hits[nth][:4])


def center(rect: pymupdf.Rect) -> list:
    return [(rect.x0 + rect.x1) / 2, (rect.y0 + rect.y1) / 2]


def revision() -> int:
    return document.info()["revision"]


def spans(page: pymupdf.Page) -> list:
    out = []
    for block in page.get_text("dict")["blocks"]:
        for line in block.get("lines", []):
            for span in line["spans"]:
                out.append((span, tuple(line["dir"])))
    return out


def norm(s: str) -> str:
    return " ".join(s.replace("\xa0", " ").replace("\xad", "-").split())


def render(page: pymupdf.Page) -> np.ndarray:
    pix = page.get_pixmap(matrix=pymupdf.Matrix(2, 2), alpha=False)
    return np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, pix.n).copy()


def snapshot(page_no: int) -> dict:
    with document.locked() as doc:
        page = doc[page_no]
        return {
            "text": page.get_text(),
            "words": page.get_text("words"),
            "drawings": [(d["rect"], d.get("fill"), d.get("color")) for d in page.get_drawings()],
            "images": [tuple(page.get_image_bbox(i)) for i in page.get_images(full=True)],
            "pixels": render(page),
            "rotation_matrix": page.rotation_matrix,
            "annots": len(list(page.annots())),
        }


def same_rect(a, b, tol=0.1) -> bool:
    return all(abs(x - y) <= tol for x, y in zip(a, b))


def expect_refusal(code: str, fn, *args):
    before = document.info()
    with pytest.raises(DocumentError) as err:
        fn(*args)
    assert err.value.code == code, err.value.detail
    after = document.info()
    assert after["revision"] == before["revision"]
    assert after["modified"] == before["modified"]
    assert after["can_undo"] == before["can_undo"]
    return err.value


# ---- point 1: the test files ------------------------------------------------------

def test_point1_test_files_are_what_they_claim():
    def fonts_of(data):
        doc = pymupdf.open("pdf", data)
        return doc, doc[0].get_fonts(full=True)

    doc, f = fonts_of(e04_pdfs.base14_pdf())
    assert any(x[1] == "n/a" and x[3] == "Helvetica" for x in f)
    doc, f = fonts_of(e04_pdfs.arial_full_pdf())
    assert any(x[1] == "ttf" and not re.match(r"[A-Z]{6}\+", x[3]) for x in f)
    doc, f = fonts_of(e04_pdfs.arial_subset_pdf())
    assert any(re.match(r"[A-Z]{6}\+Arial", x[3]) for x in f)
    doc, _ = fonts_of(e04_pdfs.repeated_pdf())
    assert doc[0].get_text().count("Total") == 2
    doc, _ = fonts_of(e04_pdfs.decorated_pdf())
    assert len(doc[0].get_drawings()) >= 3 and len(doc[0].get_images()) == 1
    doc, _ = fonts_of(e04_pdfs.amount_pdf())
    assert "1 234,56 €" in norm(doc[0].get_text())
    doc, _ = fonts_of(e04_pdfs.rotated_pdf())
    assert doc[0].rotation == 90
    doc, f = fonts_of(e04_pdfs.xobject_pdf())
    assert doc[0].get_xobjects() and all(x[6] != 0 for x in f)
    doc, _ = fonts_of(e04_pdfs.no_tounicode_pdf())
    assert "�" in doc[0].get_text()
    assert all(doc.xref_get_key(x[0], "ToUnicode")[0] == "null" for x in doc[0].get_fonts(full=True)
               if x[2] == "Type0")


# ---- point 2: locate -------------------------------------------------------------

@pytest.mark.parametrize("name", list(e04_pdfs.CASES))
def test_point2_locate_reads_the_word(name):
    word, page_no = open_case(name)
    rect = word_rect(word, page_no)
    found = textedit.locate(page_no, [center(rect)])
    assert found["text"] == word
    assert same_rect(found["rect"], rect)
    with document.locked() as doc:
        page = doc[page_no]
        span = next(s for s, _d in spans(page) if word in s["text"])
        base_font = [x[3] for x in page.get_fonts(full=True)]
        # origin and direction read by PyMuPDF: the first character of the word
        first, line_dir = next((ch, tuple(line["dir"]))
                               for b in page.get_text("rawdict")["blocks"] for line in b.get("lines", [])
                               for s in line["spans"] for ch in s["chars"]
                               if rect.contains((pymupdf.Rect(ch["bbox"]).tl + pymupdf.Rect(ch["bbox"]).br) / 2))
    assert first["c"] == word[0]
    assert math.dist(found["origin"], first["origin"]) <= 0.01
    assert all(abs(a - b) < 1e-3 for a, b in zip(found["dir"], line_dir))
    # the BaseFont of the font object, without prefix (B30 of step 25: no longer the name of the
    # span, the PostScript name of the file for a font embedded whole)
    assert found["font"] in {re.sub(r"^[A-Z]{6}\+", "", b) for b in base_font}
    assert "+" not in found["font"]
    assert found["partial"] is (name == "arial_subset")
    assert any(re.match(r"[A-Z]{6}\+", b) for b in base_font) is found["partial"]
    assert abs(found["size"] - span["size"]) <= 0.01
    assert found["color"] == "#%06x" % span["color"]
    assert re.fullmatch(r"#[0-9a-f]{6}", found["color"])
    assert info_modified() is False


def info_modified():
    return document.info()["modified"]


def test_point2_locate_values_of_known_files():
    open_case("arial_full")
    found = textedit.locate(0, [center(word_rect("Facture"))])
    assert (found["font"], found["size"], found["color"]) == ("Arial Regular", 12.0, "#cc1a1a")
    assert abs(found["origin"][1] - 100) < 0.01
    open_case("arial_subset")
    found = textedit.locate(0, [center(word_rect("Facture"))])
    assert found["font"] == "Arial Regular" and found["partial"] is True


def test_point2_point_outside_any_word_is_refused_without_effect():
    open_case("base14")
    expect_refusal("textedit_no_word", textedit.locate, 0, [[500, 700]])
    expect_refusal("textedit_no_word", textedit.replace, 0, [[500, 700]], "x", revision())


# ---- points 6, 12: the correction on every file ---------------------------------

@pytest.mark.parametrize("name", list(e04_pdfs.CASES))
def test_points_6_12_correction_erases_and_keeps_neighbours(name):
    word, page_no = open_case(name)
    rect = word_rect(word, page_no)
    before = snapshot(page_no)
    textedit.replace(page_no, [center(rect)], NEW, revision())
    after = snapshot(page_no)
    with document.locked() as doc:
        page = doc[page_no]
        clip = page.get_text(clip=rect)
        new_spans = [(s, d) for s, d in spans(page) if NEW in s["text"]]
        new_rect = pymupdf.Rect(new_spans[0][0]["bbox"])
    # point 6 (condition 2 of the frame)
    assert word not in clip
    assert after["text"].count(word) == before["text"].count(word) - 1
    assert NEW in norm(after["text"])
    if name == "repeated":
        assert same_rect(word_rect(word, page_no), word_rect(word, page_no))
        others = [w for w in after["words"] if w[4] == word]
        assert len(others) == 1 and same_rect(others[0][:4], [w for w in before["words"] if w[4] == word][1][:4])
    # point 7 is checked against the PDF itself by test_e04_b02_point_7_origine_et_direction_du.py
    # point 12: other words, drawings, images, pixels, no annotation
    kept = [w for w in before["words"] if not same_rect(w[:4], rect, 0.01)]
    for w in kept:
        assert any(w[4] == v[4] and same_rect(w[:4], v[:4]) for v in after["words"]), w
    assert len(after["drawings"]) == len(before["drawings"])
    for a, b in zip(before["drawings"], after["drawings"]):
        assert same_rect(a[0], b[0]) and a[1] == b[1] and a[2] == b[2]
    assert after["images"] == before["images"]
    assert after["annots"] == 0
    zone = (rect | new_rect) + (-2, -2, 2, 2)
    shown = zone * before["rotation_matrix"]
    shown.normalize()
    x0, y0 = max(int(math.floor(shown.x0 * 2)), 0), max(int(math.floor(shown.y0 * 2)), 0)
    x1, y1 = int(math.ceil(shown.x1 * 2)), int(math.ceil(shown.y1 * 2))
    a, b = before["pixels"].copy(), after["pixels"].copy()
    assert a.shape == b.shape
    a[y0:y1, x0:x1] = 0
    b[y0:y1, x0:x1] = 0
    assert np.array_equal(a, b), f"{int((a != b).any(axis=2).sum())} pixels changed outside {zone}"


def test_point12_background_under_the_word_keeps_its_colour():
    word, _ = open_case("decorated")
    rect = word_rect(word)
    found = textedit.locate(0, [center(rect)])
    # a pixel inside the word rectangle, above the capitals: fill only, no letter
    x, y = (rect.x0 + rect.x1) / 2, found["origin"][1] - 0.88 * found["size"]
    before = snapshot(0)["pixels"][int(y * 2), int(x * 2)].tolist()
    textedit.replace(0, [center(rect)], NEW, revision())
    after = snapshot(0)["pixels"][int(y * 2), int(x * 2)].tolist()
    assert before == after
    assert before != [255, 255, 255]


# ---- points 8 and 9: fonts -------------------------------------------------------

def read_span(text: str):
    with document.locked() as doc:
        return next(s for s, _d in spans(doc[0]) if text in s["text"])


@pytest.mark.parametrize("name,new,expected", [
    ("base14", "Prix été 3 €", "Helvetica"),
    ("arial_full", "Avoir Ω", "ArialMT"),
    ("arial_subset", "Fracture", "Arial Regular"),
])
def test_point8_original_font_is_reused(name, new, expected):
    word, _ = open_case(name)
    result = textedit.replace(0, [center(word_rect(word))], new, revision())
    assert result["substituted"] is False
    assert read_span(new.split()[0])["font"] == expected


@pytest.mark.parametrize("name,new,original,replacement,read", [
    ("arial_subset", "Avoir", "Arial Regular", "Arial", "ArialMT"),
    ("base14", "Ωmega", "Helvetica", "Arial", "ArialMT"),
])
def test_point9_replacement_font_is_said(name, new, original, replacement, read):
    word, _ = open_case(name)
    result = textedit.replace(0, [center(word_rect(word))], new, revision())
    assert result["substituted"] is True
    assert (result["original_font"], result["font"]) == (original, replacement)
    assert read_span(new)["font"] == read


def test_point9_replacement_follows_the_family():
    assert fonts.replacement("abc", fonts.FLAG_SERIF).name == "Times New Roman"
    assert fonts.replacement("abc", fonts.FLAG_MONO).name == "Courier New"
    assert fonts.replacement("abc", 0).name == "Arial"
    assert fonts.replacement("abc", fonts.FLAG_BOLD | fonts.FLAG_ITALIC).name == "Arial gras italique"
    assert fonts.replacement("abc", 0, "Times-Bold").name == "Times New Roman gras"


def test_point9_base14_reused_under_its_name():
    open_case("base14")
    with document.locked() as doc:
        plan = fonts.choose(doc[0], "Avoir", next(s for s, _d in spans(doc[0]) if "Facture" in s["text"]))
    assert (plan.kind, plan.code, plan.substituted) == ("base14", "helv", False)


def test_point9_replacement_falls_back_to_base14_when_file_missing(monkeypatch, tmp_path):
    monkeypatch.setattr(fonts, "FONTS_DIR", str(tmp_path))
    plan = fonts.replacement("abc", fonts.FLAG_SERIF)
    assert (plan.kind, plan.code) == ("base14", "tiro")


def test_point8_each_letter_checked_before_measure(monkeypatch):
    open_case("arial_full")
    checked = []
    real_has, real_len = pymupdf.Font.has_glyph, pymupdf.Font.text_length

    def has_glyph(self, chr, *a, **k):
        checked.append(chr)
        return real_has(self, chr, *a, **k)

    def text_length(self, text, *a, **k):
        assert all(ord(c) in checked for c in text), "measured before checking every letter"
        return real_len(self, text, *a, **k)

    monkeypatch.setattr(pymupdf.Font, "has_glyph", has_glyph)
    monkeypatch.setattr(pymupdf.Font, "text_length", text_length)
    with document.locked() as doc:
        span = next(s for s, _d in spans(doc[0]) if "Facture" in s["text"])
        plan = fonts.replacement("Ωmega")
        plan.width("Ωmega", 12)
        with pytest.raises(DocumentError) as err:
            fonts.choose(doc[0], "\U0001F600", span)
    assert err.value.code == "textedit_glyph_missing"


# ---- point 10: room and reduction ------------------------------------------------------

def test_point10_wider_text_is_reduced_to_fit_up_to_the_next_word():
    word, _ = open_case("base14")
    rect = word_rect(word)
    next_word = word_rect("du")
    new = "Facturations"
    result = textedit.replace(0, [center(rect)], new, revision())
    assert result["reduced"] is True
    assert 6 <= result["size"] < 12 and result["original_size"] == 12
    span = read_span(new)
    assert abs(span["size"] - result["size"]) <= 0.1
    assert span["bbox"][2] <= next_word.x0 + 0.1


def test_point10_room_runs_to_the_page_edge_without_next_word():
    open_case("repeated")
    rect = word_rect("partiel")
    new = "x" * 75
    result = textedit.replace(0, [center(rect)], new, revision())
    with document.locked() as doc:
        width = doc[0].rect.width
    span = read_span(new)
    assert span["bbox"][2] <= width + 0.1
    assert result["reduced"] and span["bbox"][2] > rect.x1 + 100


def test_point10_three_neighbour_corrections_stay_separate_words_and_undo():
    """B23 category: a correction, reduced or not, never glues its text to the next or
    the previous word; each corrected word keeps its origin; three Annuler restore."""
    _word, _ = open_case("base14")
    with document.locked() as doc:
        original = (doc[0].read_contents(), doc[0].get_text("words"))
    line = ["Objet", "Facture", "du", "mois"]
    starts = {w: word_rect(w).x0 for w in line}
    base = word_rect("mois").y1
    current = list(line)
    for i, (old, new) in enumerate([("Objet", "Jeanpierre"), ("Facture", "EUR"), ("du", "au")]):
        result = textedit.replace(0, [center(word_rect(old))], new, revision())
        assert result["reduced"] is (i == 0), result
        current[line.index(old)] = new
        with document.locked() as doc:
            read = [w for w in doc[0].get_text("words") if abs(w[3] - base) < 3]
        assert sorted(w[4] for w in read) == sorted(current), read
        for w in read:
            assert abs(w[0] - starts[line[current.index(w[4])]]) <= 0.1, (w, starts)
        found = textedit.locate(0, [center(word_rect(new))])
        assert found["words"] == [new], found
    for _ in range(3):
        document.undo()
    with document.locked() as doc:
        assert (doc[0].read_contents(), doc[0].get_text("words")) == original


def test_point10_text_too_long_even_at_half_is_refused():
    word, _ = open_case("base14")
    err = expect_refusal("textedit_too_long", textedit.replace, 0, [center(word_rect(word))],
                         "beaucoup trop long pour tenir", revision())
    assert err.extra == {"size": 12.0, "min_size": 6.0}


# ---- point 11: empty text ------------------------------------------------------------

def test_point11_empty_text_erases_without_writing():
    word, _ = open_case("arial_full")
    rect = word_rect(word)
    before = snapshot(0)
    with document.locked() as doc:
        fonts_before = len(doc[0].get_fonts())
    textedit.replace(0, [center(rect)], "", revision())
    after = snapshot(0)
    with document.locked() as doc:
        assert word not in doc[0].get_text(clip=rect)
        assert len(doc[0].get_fonts()) == fonts_before
    assert after["text"].count(word) == before["text"].count(word) - 1
    assert len(after["words"]) == len(before["words"]) - 1


# ---- point 13: refusals ------------------------------------------------------------

def test_point13_unreadable_word_is_refused():
    document.open_bytes(e04_pdfs.no_tounicode_pdf(), name="u.pdf")
    with document.locked() as doc:
        w = next(w for w in doc[0].get_text("words") if "�" in w[4])
    expect_refusal("textedit_unreadable", textedit.locate, 0, [center(pymupdf.Rect(w[:4]))])
    expect_refusal("textedit_unreadable", textedit.replace, 0, [center(pymupdf.Rect(w[:4]))],
                   "x", revision())


def test_point13_oblique_word_is_refused():
    document.open_bytes(e04_pdfs.oblique_pdf(), name="o.pdf")
    with document.locked() as doc:
        w = next(w for w in doc[0].get_text("words") if w[4] == "Penché")
        point = next(ch["origin"] for b in doc[0].get_text("rawdict")["blocks"]
                     for l in b["lines"] for s in l["spans"] for ch in s["chars"] if ch["c"] == "n")
    expect_refusal("textedit_direction", textedit.locate, 0, [[point[0], point[1] - 3]])
    assert w


# ---- point 4: several words of a line --------------------------------------------------

def test_point4_shift_selection_replaces_the_whole_amount():
    open_case("amount")
    first, last = word_rect("1"), word_rect("€")
    found = textedit.locate(0, [center(first), center(last)])
    assert found["words"] == ["1", "234,56", "€"]
    textedit.replace(0, [center(first), center(last)], "2 000,00 €", revision())
    with document.locked() as doc:
        text = norm(doc[0].get_text())
        words = [w[4] for w in doc[0].get_text("words")]
    assert "1 234,56" not in text and "234,56" not in words
    assert "2 000,00 €" in text
    assert "Montant" in words and "TTC" in words


def test_point4_words_of_two_lines_are_refused():
    open_case("base14")
    expect_refusal("textedit_not_same_line", textedit.locate, 0,
                   [center(word_rect("Facture")), center(word_rect("Ligne", nth=1))])


# ---- point 14: undo, redo ---------------------------------------------------------------

def test_point14_correction_is_undone_and_redone():
    word, _ = open_case("arial_subset")
    textedit.replace(0, [center(word_rect(word))], NEW, revision())
    info = document.info()
    assert info["undo_label"] == "Correction du texte" and info["modified"]
    document.undo()
    with document.locked() as doc:
        assert word in doc[0].get_text() and NEW not in doc[0].get_text()
    document.redo()
    with document.locked() as doc:
        assert word not in doc[0].get_text() and NEW in doc[0].get_text()


# ---- point 15: save as, reopen ------------------------------------------------------------
# In tests/test_e04_b10_point_15_la_recherche_de_l.py: the strings of the text
# operators of every stream are decoded through the fonts (defect B10).


# ---- point 12: links, form fields and annotations are left as they were ---------------------

def test_point12_links_fields_and_annotations_stay():
    doc = pymupdf.open("pdf", e04_pdfs.base14_pdf())
    page = doc[0]
    word = pymupdf.Rect([w for w in page.get_text("words") if w[4] == "Facture"][0][:4])
    far = pymupdf.Rect(300, 600, 360, 620)
    page.insert_link({"kind": pymupdf.LINK_URI, "from": word, "uri": "https://example.org/mot"})
    page.insert_link({"kind": pymupdf.LINK_GOTO, "from": far, "page": 0, "to": pymupdf.Point(0, 0)})
    for name, rect in (("sur_le_mot", word + (0, 0, 20, 0)), ("loin", far + (0, 40, 0, 40))):
        field = pymupdf.Widget()
        field.field_name, field.field_type = name, pymupdf.PDF_WIDGET_TYPE_TEXT
        field.rect, field.field_value = rect, "valeur " + name
        page.add_widget(field)
    page.add_highlight_annot(word)
    page.add_text_annot((400, 700), "Commentaire")

    def state(p):
        return (sorted((a.type[1], tuple(round(v, 2) for v in a.rect), a.info["content"])
                       for a in p.annots()),
                sorted((link["kind"], tuple(round(v, 2) for v in link["from"]), link.get("uri"))
                       for link in p.get_links()),
                sorted((w.field_name, tuple(round(v, 2) for v in w.rect), w.field_value)
                       for w in p.widgets()))

    data = doc.tobytes()
    before = state(pymupdf.open("pdf", data)[0])
    assert len(before[0]) == 2 and len(before[1]) == 2 and len(before[2]) == 2, before
    document.open_bytes(data, name="liens.pdf")
    textedit.replace(0, [center(word)], NEW, revision())
    with document.locked() as d:
        page = pymupdf.open("pdf", d.tobytes())[0]  # loaded again: links read afresh
    assert "Facture" not in page.get_text() and NEW in page.get_text()
    assert state(page) == before


def test_point12_pending_redaction_is_refused_without_effect():
    doc = pymupdf.open("pdf", e04_pdfs.base14_pdf())
    doc[0].add_redact_annot(pymupdf.Rect(300, 600, 360, 620))
    document.open_bytes(doc.tobytes(), name="caviardage.pdf")
    rev = revision()
    expect_refusal("textedit_pending_redaction", textedit.replace, 0,
                   [center(word_rect("Facture"))], NEW, rev)
    assert revision() == rev and not info_modified()
    with document.locked() as d:
        assert "Facture" in d[0].get_text()
        assert [a.type[1] for a in d[0].annots()] == ["Redact"]


# ---- points 3 and 5 at the API, input bounds ------------------------------------------------

@pytest.fixture
def api(make_server):
    server = make_server()

    def call(path, body=None, content=None):
        kwargs = {"json": body} if content is None else {"content": content,
                                                         "headers": {**server.headers(), "Content-Type": "application/json"}}
        kwargs.setdefault("headers", server.headers())
        return httpx.post(f"{server.url}{path}", timeout=30, **kwargs)

    return call


def test_api_locate_and_replace_trust_nothing_from_the_page(api):
    word, _ = open_case("arial_full")
    pt = center(word_rect(word))
    r = api("/api/textedit/locate", {"page": 0, "points": [pt]})
    assert r.status_code == 200 and r.json()["text"] == word and r.json()["display_rect"]
    r = api("/api/textedit/replace", {"page": 0, "points": [pt], "text": NEW, "revision": revision(),
                                      "font": "Courier", "size": 40, "color": "#00ff00",
                                      "rect": [0, 0, 595, 842]})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["info"]["modified"] and body["size"] == 12.0 and not body["substituted"]
    span = read_span(NEW)
    assert (span["font"], round(span["size"], 1), "#%06x" % span["color"]) == ("ArialMT", 12.0, "#cc1a1a")
    with document.locked() as doc:
        assert doc[0].get_text().count("Objet") == 1


@pytest.mark.parametrize("body,code", [
    ([1, 2], "textedit_bad_request"),
    ({"page": "0", "points": [[100, 95]]}, "textedit_bad_request"),
    ({"page": True, "points": [[100, 95]]}, "textedit_bad_request"),
    ({"page": 7, "points": [[100, 95]]}, "no_such_page"),
    ({"page": 0, "points": []}, "textedit_bad_request"),
    ({"page": 0, "points": [[1, 2], [3, 4], [5, 6]]}, "textedit_bad_request"),
    ({"page": 0, "points": [["a", 2]]}, "textedit_bad_request"),
])
def test_api_locate_bounds(api, body, code):
    open_case("base14")
    r = api("/api/textedit/locate", body)
    assert r.status_code >= 400 and r.json()["error"] == code


def test_api_locate_refuses_nan(api):
    open_case("base14")
    r = api("/api/textedit/locate", content=b'{"page": 0, "points": [[NaN, 95]]}')
    assert r.status_code == 422 and r.json()["error"] == "textedit_bad_request"
    for raw in (b'{"page": 0, "points": [[1e400, 95]]}', b'{"page": 0, "points": [[-Infinity, 95]]}',
                b'not json'):
        r = api("/api/textedit/locate", content=raw)
        assert r.status_code >= 400 and r.json().get("error", "") in ("textedit_bad_request", ""), raw


# The bound of 500 characters: test_e04_b03_test_des_500_caracteres_toujours_vrai.py.
@pytest.mark.parametrize("text,code", [
    ("deux\nlignes", "textedit_control_char"),
    ("tab\tici", "textedit_control_char"),
    ("bidi‮ici", "textedit_control_char"),
    (12, "textedit_bad_request"),
    ("\U0001F600", "textedit_glyph_missing"),
])
def test_api_replace_bounds(api, text, code):
    word, _ = open_case("base14")
    before = document.info()
    r = api("/api/textedit/replace", {"page": 0, "points": [center(word_rect(word))], "text": text,
                                      "revision": revision()})
    assert r.status_code >= 400 and r.json()["error"] == code
    assert document.info()["revision"] == before["revision"] and not document.info()["modified"]


def test_api_replace_refuses_a_stale_revision(api):
    word, _ = open_case("base14")
    pt = center(word_rect(word))
    for rev in (revision() - 1, None, "1"):
        r = api("/api/textedit/replace", {"page": 0, "points": [pt], "text": NEW, "revision": rev})
        assert r.status_code >= 400
        assert r.json()["error"] in ("textedit_stale", "textedit_bad_request")
    assert not document.info()["modified"]


# ---- point 16: contract for step 05 ---------------------------------------------------------

def test_point16_erase_and_write_without_the_api():
    doc = pymupdf.open("pdf", e04_pdfs.decorated_pdf())
    page = doc[0]
    image = pymupdf.Rect(page.get_image_bbox(page.get_images(full=True)[0]))
    textedit.erase(page, image + (5, 5, -5, -5), images=pymupdf.PDF_REDACT_IMAGE_PIXELS)
    pix = page.get_pixmap(clip=pymupdf.Rect(center(image), center(image)) + (-1, -1, 1, 1))
    assert pix.pixel(0, 0) == (255, 255, 255)  # the pixels of the image are blanked
    assert not list(page.annots())
    plan = textedit.write(page, (72, 400), "Écrit par 05", 11, "#123456")
    assert plan.substituted is True and plan.name == "Arial"
    span = next(s for s, _d in spans(page) if "Écrit" in s["text"])
    assert math.dist(span["origin"], (72, 400)) < 0.5 and "#%06x" % span["color"] == "#123456"
    textedit.write(page, (300, 600), "Vertical", 11, (1, 0, 0), direction=(0, -1),
                   font=fonts.choose(page, "Vertical", flags=fonts.FLAG_SERIF))
    span, d = next((s, d) for s, d in spans(page) if "Vertical" in s["text"])
    assert d == (0.0, -1.0) and span["font"] == "TimesNewRomanPSMT"
    for fn in (textedit.erase, textedit.write, fonts.choose):
        assert fn.__doc__
    for key in ("images", "graphics", "fill"):
        assert key in inspect.signature(textedit.erase).parameters
    assert inspect.signature(textedit.erase).parameters["images"].default == pymupdf.PDF_REDACT_IMAGE_NONE
    assert inspect.signature(textedit.erase).parameters["graphics"].default == pymupdf.PDF_REDACT_LINE_ART_NONE
    assert "step 05" in textedit.__doc__


def test_erase_corrects_the_shift_of_mupdf_in_the_middle_of_a_line():
    doc = pymupdf.open("pdf", e04_pdfs.base14_pdf())
    page = doc[0]
    before = {w[4]: w[:4] for w in page.get_text("words") if 85 < w[1] < 90}
    r = pymupdf.Rect(before["Facture"])
    textedit.erase(page, pymupdf.Rect(r.x0 + 2, r.y0 + 6, r.x1 - 2, r.y1 - 6))
    after = {w[4]: w[:4] for w in page.get_text("words") if 85 < w[1] < 90}
    assert "Facture" not in after
    for w in ("Objet", "du", "mois"):
        assert same_rect(before[w], after[w]), (w, before[w], after[w])


# ---- the letters written are the letters drawn, every font format (B11, B14, B17, B18) --------

FORMATS = {  # name -> (builder, original font name read back, subset)
    "truetype_entiere": (e04_pdfs.arial_full_pdf, "ArialMT", False),
    "truetype_partielle": (e04_pdfs.arial_subset_pdf, "Arial Regular", True),
    "cff_entiere": (e04_pdfs.cff_full_pdf, "NimbusRoman-Regular", False),
    "cff_partielle": (e04_pdfs.cff_subset_pdf, "Nimbus Roman Regular", True),
    "base14": (e04_pdfs.base14_pdf, "Helvetica", False),
}


def notdef_glyphs(page: pymupdf.Page) -> list:
    """Characters of the page that MuPDF draws with glyph 0 (the .notdef box)."""
    return [chr(c[0]) for span in page.get_texttrace() for c in span["chars"] if c[1] == 0]


@pytest.mark.parametrize("new", ["Facteur", "Zygote"])
@pytest.mark.parametrize("fmt", list(FORMATS))
def test_fonts_original_font_reused_only_when_it_draws_every_letter(fmt, new):
    build, original, subset = FORMATS[fmt]
    document.open_bytes(build(), name=f"{fmt}.pdf")
    with document.locked() as doc:
        assert not notdef_glyphs(doc[0])
    result = textedit.replace(0, [center(word_rect("Facture"))], new, revision())
    # Every letter of "Facteur" is in the line; Z, y and g are not kept by a subset.
    substituted = subset and new == "Zygote"
    assert result["substituted"] is substituted, result
    with document.locked() as doc:
        page = doc[0]
        assert new in page.get_text(), page.get_text()
        assert not notdef_glyphs(page), notdef_glyphs(page)
    if not substituted:
        assert read_span(new)["font"] == original


TYPOGRAPHIC = "12-03 l’été 5 € — x"


@pytest.mark.parametrize("fmt", list(FORMATS) + ["amount"])
def test_fonts_typographic_characters_read_back_as_typed_and_found_after_save(fmt):
    if fmt == "amount":
        data, word = e04_pdfs.amount_pdf(), "TTC"
    else:
        data, word = FORMATS[fmt][0](), "mois"
    document.open_bytes(data, name=f"{fmt}.pdf")
    textedit.replace(0, [center(word_rect(word))], TYPOGRAPHIC, revision())
    with document.locked() as doc:
        page = doc[0]
        assert TYPOGRAPHIC in page.get_text(), page.get_text()
        assert not notdef_glyphs(page)
        saved = pymupdf.open("pdf", doc.tobytes(garbage=3, deflate=True))
    assert TYPOGRAPHIC in saved[0].get_text()
    assert saved[0].search_for("12-03")


@pytest.mark.parametrize("fmt", ["truetype_entiere", "cff_entiere", "base14"])
def test_fonts_no_break_space_reads_back_as_a_space(fmt):
    document.open_bytes(FORMATS[fmt][0](), name=f"{fmt}.pdf")
    textedit.replace(0, [center(word_rect("mois"))], "1\xa0234", revision())
    with document.locked() as doc:
        text = doc[0].get_text()
    assert "1\xa0234" in text or "1 234" in text, text


def test_fonts_written_tounicode_prefers_the_plain_character():
    data = fonts._tounicode(open(e04_pdfs.ARIAL, "rb").read()).decode("ascii")
    hyphen = pymupdf.Font(fontfile=e04_pdfs.ARIAL).has_glyph(ord("-"))
    assert f"<{hyphen:04x}> <002d>" in data
    assert not re.search(r"<[0-9a-f]{4}> <00ad>", data)


# ---- coordinate spaces: rotation x cropbox (defects B15, B16) -------------------------------

CROPS = {
    "egale": None,
    "decalee": pymupdf.Rect(100, 100, 500, 742),  # starts away from the corner of the mediabox
    "courte": pymupdf.Rect(0, 0, 595, 712),  # shorter than the mediabox
}


def framed_pdf(rotation: int, crop) -> bytes:
    """Words in the top left band of the cropbox and in the middle, on a rotated, cropped page."""
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    page.insert_text((108, 114), "Haut Facture voisin", fontsize=12, fontname="helv")
    page.insert_text((200, 400), "Milieu Montant suivant", fontsize=12, fontname="helv")
    if crop is not None:
        page.set_cropbox(crop)
    page.set_rotation(rotation)
    return doc.tobytes()


def first_origin(page: pymupdf.Page, word: str, near: pymupdf.Rect) -> pymupdf.Point:
    for block in page.get_text("rawdict")["blocks"]:
        for line in block.get("lines", []):
            for span in line["spans"]:
                for ch in span["chars"]:
                    if ch["c"] == word[0] and pymupdf.Rect(ch["bbox"]).intersects(near):
                        return pymupdf.Point(ch["origin"])
    raise AssertionError(f"{word[0]!r} not found near {near}")


@pytest.mark.parametrize("crop", list(CROPS))
@pytest.mark.parametrize("rotation", [0, 90, 180, 270])
def test_spaces_every_word_found_and_corrected_in_place(rotation, crop):
    data = framed_pdf(rotation, CROPS[crop])
    document.open_bytes(data, name="cadre.pdf")
    with document.locked() as doc:
        page = doc[0]
        assert page.rotation == rotation
        expected = [(w[4], pymupdf.Rect(w[:4])) for w in page.get_text("words")]
        engine = [(w.text, w.rect) for w in textedit.page_words(page)]
    assert len(expected) == 6
    # every word get_text reads is a word of the engine, at the same place, and located
    assert len(engine) == len(expected)
    for (t, r), (t2, r2) in zip(expected, engine):
        assert t == t2 and same_rect(r, r2), (t, r, t2, r2)
        assert textedit.locate(0, [center(r)])["text"] == t
    for target in ("Facture", "Montant"):
        rect = word_rect(target)
        with document.locked() as doc:
            old_origin = first_origin(doc[0], target, rect)
        before = [(t, r) for t, r in expected if t != target]
        textedit.replace(0, [center(rect)], NEW, revision())
        with document.locked() as doc:
            page = doc[0]
            words = [(w[4], pymupdf.Rect(w[:4])) for w in page.get_text("words")]
            assert target not in page.get_text()
            hit = [r for t, r in words if t == NEW and r.intersects(rect)]
            assert hit, words
            new_origin = first_origin(page, NEW, hit[0])
        assert abs(new_origin.x - old_origin.x) <= 0.5 and abs(new_origin.y - old_origin.y) <= 0.5, (
            target, old_origin, new_origin)
        for t, r in before:
            if t == NEW:
                continue
            assert any(t == t2 and same_rect(r, r2) for t2, r2 in words), (t, r, words)
        expected = words


# ---- every word of a line is a neighbour alike (B01, B23, B27, B28) ----------------------------

SEGOE = Path(e04_pdfs.ARIAL).with_name("segoeui.ttf")


def narrow_space_pdf() -> bytes:
    """An amount with U+202F between the thousands (0.137 em in Segoe UI), Arial without it."""
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    page.insert_font(fontname="F0", fontfile=str(SEGOE) if SEGOE.exists() else e04_pdfs.ARIAL)
    page.insert_text((72, 150), "Montant : 1 234,56 € TTC", fontsize=12, fontname="F0")
    return doc.tobytes(garbage=3, deflate=True)


def negative_tw_pdf() -> bytes:
    """'Objet Facture du mois' in Helvetica 12 with -1.7 Tw: spaces of 0.137 em."""
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    font = doc.get_new_xref()
    doc.update_object(font, "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica "
                            "/Encoding /WinAnsiEncoding >>")
    doc.xref_set_key(page.xref, "Resources", f"<< /Font << /F1 {font} 0 R >> >>")
    x = doc.get_new_xref()
    doc.update_object(x, "<<>>")
    doc.update_stream(x, b"BT /F1 12 Tf -1.7 Tw 1 0 0 1 72 742 Tm (Objet Facture du mois) Tj ET")
    doc.xref_set_key(page.xref, "Contents", f"{x} 0 R")
    return doc.tobytes(garbage=3, deflate=True)


DOUBLED_LINES = ("Montant 150 000 euros", "Total HT 1 000,00 €", "Code aa bb cc dd", "Le 11/11/2011 payé 00 11")


def doubled_pdf(font: str) -> bytes:
    """Lines of doubled letters and digits in ``font`` (helv, cour or Arial), where a
    letter moved back by one advance lands on the old place of the same letter."""
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    if font == "arial":
        page.insert_font(fontname="F0", fontfile=e04_pdfs.ARIAL)
        font = "F0"
    for i, line in enumerate(DOUBLED_LINES):
        page.insert_text((72, 150 + 40 * i), line, fontsize=12, fontname=font)
    return doc.tobytes(garbage=3, deflate=True)


def line_builds() -> dict:
    builds = {name: build for name, (build, _w, _p) in e04_pdfs.CASES.items()}
    builds.update(narrow_space=narrow_space_pdf, negative_tw=negative_tw_pdf)
    for font in ("helv", "arial", "cour"):
        builds[f"doubled_{font}"] = lambda font=font: doubled_pdf(font)
    return builds


def lines_of(data: bytes) -> list:
    """Baselines (y) of the horizontal lines of page 0 that carry at least three words."""
    doc = pymupdf.open("pdf", data)
    bases = {}
    for w in textedit.page_words(doc[0]):
        if w.dir == (1.0, 0.0):
            y = round(w.chars[0]["origin"][1], 1)
            bases[y] = bases.get(y, 0) + 1
    return [y for y, n in sorted(bases.items()) if n >= 3]


LINES = [(name, y) for name, build in line_builds().items() for y in lines_of(build())]
ORDERS = {  # word slots of three neighbours: L, M, R
    "left then right": "LM",
    "right then left": "ML",
    "left to right": "LMR",
    "middle last": "LRM",
    "middle last, right first": "RLM",
}
KINDS = ("shorter", "longer", "empty")


def new_text(word: str, kind: str) -> str:
    """A text the user can type (the hyphen of Arial reads U+00AD, refused in a new text)."""
    word = word.replace("\xad", "-")
    if kind == "empty":
        return ""
    if kind == "shorter":
        return word[:-1] or "x"
    return (word * 2)[:len(word) + max(1, len(word) // 2)]


def words_on(y: float) -> list:
    """(text, origin, rect) of the words on baseline ``y``, in writing order."""
    with document.locked() as doc:
        found = [(w.text, pymupdf.Point(w.chars[0]["origin"]), pymupdf.Rect(w.rect))
                 for w in textedit.page_words(doc[0]) if abs(w.chars[0]["origin"][1] - y) <= 3]
    return sorted(found, key=lambda w: w[1].x)


def differences(expected: dict, y: float) -> list:
    """What the line shows against ``expected`` (slot -> (text, origin)): every word
    keeps its text and its origin to 0.5 pt, and no word more or less."""
    got = words_on(y)
    want = sorted(expected.values(), key=lambda w: w[1].x)
    if [t for t, _o, _r in got] != [t for t, _o in want]:
        return [("words", [t for t, _o, _r in got], [t for t, _o in want])]
    return [("origin", t, o, o2) for (t, o, _r), (_t, o2) in zip(got, want)
            if abs(o.x - o2.x) > 0.5 or abs(o.y - o2.y) > 0.5]


@pytest.mark.parametrize("name, y", LINES, ids=[f"{n}-{y}" for n, y in LINES])
def test_every_word_of_a_line_keeps_its_text_and_origin_whatever_the_order(name, y):
    """Two then three corrections of neighbour words, in several orders, shorter,
    longer (reduced) or empty: each is done, or refused only by point 10 (too long even
    at half); after each, every other word of the line, original or written by an
    earlier correction, keeps its text and its origin; as many Annuler give back the
    words of the file. Seed fixed, two draws of texts per order."""
    import random
    rng = random.Random(f"e04-{name}-{y}")
    build = line_builds()[name]
    failures, done = [], {k: 0 for k in KINDS}
    reduced = 0
    for order, slots in ORDERS.items():
        for _draw in range(2):
            document.open_bytes(build(), name=f"{name}.pdf", discard=True)
            original = words_on(y)
            start = rng.randrange(len(original) - 2)
            expected = {i: (t, o) for i, (t, o, _r) in enumerate(original)}
            index = {"L": start, "M": start + 1, "R": start + 2}
            applied = 0
            for slot in slots:
                i = index[slot]
                text, origin = expected[i]
                kind = rng.choice(KINDS)
                new = new_text(text, kind)
                rect = next(r for t, o, r in words_on(y) if t == text and abs(o.x - origin.x) <= 0.5)
                case = (order, slots, slot, text, kind, new)
                try:
                    result = textedit.replace(0, [center(rect)], new, revision())
                except DocumentError as exc:
                    if exc.code != "textedit_too_long":
                        failures.append((case, exc.code, str(exc.__cause__ or exc.detail)))
                        break
                    continue
                applied += 1
                done[kind] += 1
                reduced += result["reduced"]
                if new:
                    expected[i] = (new, origin)
                else:
                    del expected[i]
                diff = differences(expected, y)
                if diff:
                    failures.append((case, diff))
                    break
            for _ in range(applied):
                document.undo()
            back = [(t, round(o.x, 3), round(o.y, 3)) for t, o, _r in words_on(y)]
            if back != [(t, round(o.x, 3), round(o.y, 3)) for t, o, _r in original]:
                failures.append((order, "undo", back))
    assert not failures, failures
    # the draws exercised every kind of text, not only refusals
    assert all(done.values()), done
    if name in ("base14", "amount", "negative_tw"):
        assert reduced, "no reduced correction drawn"


# ---- point 17: French messages for every code ------------------------------------------------

def test_point17_every_code_has_its_french_message():
    sources = (ROOT / "app/engine/textedit.py").read_text(encoding="utf-8") + \
        (ROOT / "app/engine/fonts.py").read_text(encoding="utf-8") + \
        (ROOT / "app/routes/textedit.py").read_text(encoding="utf-8")
    codes = set(re.findall(r'"(textedit_[a-z_]+)"', sources))
    assert len(codes) >= 9
    script = (ROOT / "app/static/textedit.js").read_text(encoding="utf-8")
    for code in codes:
        assert re.search(rf"{code}\b", script), code

"""Step 05, scans: languages, OCR and correction on the image, engine and API
(recipe points 2 to 6, 9 to 17).

This file is the negative control of the step: it must fail when
app/engine/ocr.py is removed. The OCR runs once per scan (module fixture); each
test starts from a copy of the recognised file. The tests measure with their own
OCR (``read_words``), never with the engine's.
"""

from __future__ import annotations

import inspect
import os
import threading
import time
from pathlib import Path

import httpx
import numpy as np
import pymupdf
import pytest

from app.engine import document, ocr
from fixtures import e05_pdfs

ROOT = Path(__file__).resolve().parents[1]
TESS = e05_pdfs.tessdata_dir()
# New text of each case: letters of the same heights as the old word (point 12
# compares the heights), shorter, so that paper shows in the erased rectangle.
NEW = {"gray_png": "créé", "beige_jpeg": "payée", "repeated": "Tout", "two_pages": "Acte",
       "rotated": "écrit", "one_bit": "payant"}


def tess() -> str:
    assert TESS is not None, "no tessdata folder with fra and eng above tests/: the OCR tests cannot run"
    return str(TESS)


@pytest.fixture(autouse=True)
def _languages(monkeypatch):
    monkeypatch.setenv(ocr.ENV, tess())


@pytest.fixture(scope="module")
def recognised():
    """name -> bytes of the scan after the OCR, run once per scan."""
    out = {}
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv(ocr.ENV, tess())
        for name, (build, _word, _page) in e05_pdfs.CASES.items():
            document.close()
            document.open_bytes(build(), name=f"{name}.pdf")
            ocr.recognise()
            with document.locked() as doc:
                out[name] = doc.tobytes(no_new_id=True)
        document.close()
    return out


# ---- helpers ------------------------------------------------------------------------

def read_words(page: pymupdf.Page, clip=None) -> list:
    """(rectangle in unrotated page coordinates, word) the OCR reads on the displayed
    page, or on ``clip`` of it (unrotated coordinates), with a white margin."""
    shown = page.rect if clip is None else (pymupdf.Rect(clip) * page.rotation_matrix)
    shown.normalize()
    shown &= page.rect
    pix = page.get_pixmap(dpi=300, clip=shown, annots=False)
    pad = 20
    tmp = pymupdf.open()
    t = tmp.new_page(width=shown.width + 2 * pad, height=shown.height + 2 * pad)
    t.insert_image(pymupdf.Rect(pad, pad, pad + shown.width, pad + shown.height), pixmap=pix)
    tp = t.get_textpage_ocr(language="fra+eng", dpi=300, full=True, tessdata=tess())
    out = []
    for w in t.get_text("words", textpage=tp):
        r = pymupdf.Rect(w[:4]) + (shown.x0 - pad, shown.y0 - pad, shown.x0 - pad, shown.y0 - pad)
        r = r * page.derotation_matrix
        r.normalize()
        out.append((r, w[4]))
    tmp.close()
    return out


def image_words(doc: pymupdf.Document, page: pymupdf.Page) -> list:
    """Words the OCR reads in the image of ``page`` extracted alone, turned upright."""
    xref = page.get_images()[0][0]
    pix = pymupdf.Pixmap(doc.extract_image(xref)["image"])
    if pix.n != 1:
        pix = pymupdf.Pixmap(pymupdf.csGRAY, pix)
    arr = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.stride)[:, :pix.width]
    arr = np.ascontiguousarray(np.rot90(arr, k=-page.rotation // 90))
    up = pymupdf.Pixmap(pymupdf.csGRAY, arr.shape[1], arr.shape[0], arr.tobytes(), 0)
    tmp = pymupdf.open()
    t = tmp.new_page(width=up.width * 72 / 300, height=up.height * 72 / 300)
    t.insert_image(t.rect, pixmap=up)
    words = [w[4] for w in t.get_text("words", textpage=t.get_textpage_ocr(
        language="fra+eng", dpi=300, full=True, tessdata=tess()))]
    tmp.close()
    return words


def layer(page: pymupdf.Page) -> list:
    return [(pymupdf.Rect(w[:4]), w[4]) for w in page.get_text("words")]


def render(page: pymupdf.Page, zoom: float = 2) -> np.ndarray:
    pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), alpha=False, annots=False)
    arr = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.stride)
    return arr[:, :pix.width * pix.n].reshape(pix.height, pix.width, pix.n).astype(int)


def cells(page: pymupdf.Page, rect, zoom: float = 2) -> tuple:
    """Pixel bounds (i0, i1, j0, j1) of ``rect`` (unrotated) in ``render(page, zoom)``."""
    r = pymupdf.Rect(rect) * page.rotation_matrix
    r.normalize()
    return (max(int(r.y0 * zoom), 0), int(np.ceil(r.y1 * zoom)),
            max(int(r.x0 * zoom), 0), int(np.ceil(r.x1 * zoom)))


def grown(rect, by: float) -> pymupdf.Rect:
    return pymupdf.Rect(rect) + (-by, -by, by, by)


def center(rect) -> list:
    r = pymupdf.Rect(rect)
    return [(r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2]


def open_recognised(recognised, name: str):
    document.open_bytes(recognised[name], name=f"{name}.pdf")
    _build, word, page_no = e05_pdfs.CASES[name]
    with document.locked() as doc:
        rect = next(r for r, t in layer(doc[page_no]) if t == word)
    return word, page_no, rect


def fix(page_no: int, rect, text: str) -> dict:
    return ocr.fix(page_no, center(rect), text, document.info()["revision"])


def assert_rect_bounded(page: pymupdf.Page, result: dict, ocr_before: list, word: str, new: str):
    """The rectangle the engine left out of the pixel checks (point 13) holds in the
    old word read by our OCR before, joined to the letter boxes of the new word,
    grown by 3 points: an engine erasing wider would be caught."""
    bound = pymupdf.Rect(next(r for r, t in ocr_before if t == word))
    news = [r for r, t in layer(page) if new and t == new and r.intersects(grown(bound, 3))]
    assert bool(news) == bool(new), (new, layer(page))
    for r in news:
        bound |= r
    assert grown(bound, 3).contains(pymupdf.Rect(result["rect"])), (bound, result["rect"])


# ---- point 2: the languages ---------------------------------------------------------

def test_languages_folder_from_variable_read_at_each_call(monkeypatch, tmp_path):
    monkeypatch.setenv(ocr.ENV, str(tmp_path))
    s = ocr.status()
    assert s == {"available": False, "folder": str(tmp_path),
                 "missing": ["fra.traineddata", "eng.traineddata"], "variable": ocr.ENV}
    (tmp_path / "fra.traineddata").write_bytes(b"x")
    assert ocr.status()["missing"] == ["eng.traineddata"]
    monkeypatch.setenv(ocr.ENV, tess())
    assert ocr.status()["available"] and ocr.status()["folder"] == tess()


def test_languages_default_folder_is_beside_the_package(monkeypatch, tmp_path):
    monkeypatch.delenv(ocr.ENV, raising=False)
    assert ocr.status()["folder"] == str(ROOT / "tessdata")
    monkeypatch.setattr("sys.frozen", True, raising=False)
    monkeypatch.setattr("sys.executable", str(tmp_path / "Editeur.exe"))
    assert ocr.status()["folder"] == str(tmp_path / "tessdata")


def test_variable_set_has_no_fallback(monkeypatch, tmp_path):
    """Set to an empty folder, the variable alone counts even when tessdata/ beside app exists."""
    monkeypatch.setenv(ocr.ENV, str(tmp_path))
    monkeypatch.setattr(ocr, "_default_folder", lambda: Path(tess()))
    assert not ocr.status()["available"]


def test_no_executable_no_network_no_global_tessdata():
    source = inspect.getsource(ocr).replace(ocr.__doc__, "")  # the code, not its contract
    for banned in ("tesseract", "subprocess", "socket", "urllib", "http", "get_tessdata",
                   "pdfocr_tobytes", "pdfocr_save"):
        assert banned not in source, banned
    assert "tessdata=tessdata" in source


# ---- point 3: no languages, refused without effect ------------------------------------

@pytest.fixture
def api(make_server):
    server = make_server()

    def call(path, body=None, content=None, method="post"):
        headers = server.headers()
        if content is not None:
            return httpx.post(f"{server.url}{path}", content=content, timeout=60,
                              headers={**headers, "Content-Type": "application/json"})
        if method == "get":
            return httpx.get(f"{server.url}{path}", headers=headers, timeout=60)
        return httpx.post(f"{server.url}{path}", json=body, headers=headers, timeout=60)

    return call


def test_api_without_languages_refuses_without_effect(api, monkeypatch, tmp_path, recognised):
    monkeypatch.setenv(ocr.ENV, str(tmp_path))
    r = api("/api/ocr/status", method="get")
    assert r.status_code == 200
    assert r.json() == {"available": False, "folder": str(tmp_path),
                        "missing": ["fra.traineddata", "eng.traineddata"], "variable": ocr.ENV}
    document.open_bytes(e05_pdfs.gray_png_pdf(), name="g.pdf")
    with document.locked() as doc:
        data = doc.tobytes(no_new_id=True)
    r = api("/api/ocr/recognise", {})
    assert r.status_code == 409 and r.json()["error"] == "ocr_unavailable"
    assert r.json()["folder"] == str(tmp_path) and r.json()["missing"]
    assert not document.info()["modified"] and not document.info()["can_undo"]
    with document.locked() as doc:
        assert doc.tobytes(no_new_id=True) == data and doc[0].get_text() == ""
    document.close()
    _word, _page_no, rect = open_recognised(recognised, "gray_png")
    with document.locked() as doc:
        data = doc.tobytes(no_new_id=True)
    for path, body in (("/api/ocr/locate", {"page": 0, "point": center(rect)}),
                       ("/api/ocr/fix", {"page": 0, "point": center(rect), "text": "x",
                                         "revision": document.info()["revision"]})):
        r = api(path, body)
        assert r.status_code == 409 and r.json()["error"] == "ocr_unavailable", path
    assert not document.info()["modified"] and not document.info()["can_undo"]
    with document.locked() as doc:
        assert doc.tobytes(no_new_id=True) == data


# ---- points 4 to 7: recognise ---------------------------------------------------------

@pytest.mark.parametrize("name", list(e05_pdfs.CASES))
def test_layer_reads_the_words_on_their_place(recognised, name):
    doc = pymupdf.open("pdf", recognised[name])
    pages = range(doc.page_count)
    read = [w for n in pages for w in layer(doc[n])]
    assert [t for _r, t in read] and sorted(t for _r, t in read) == sorted(
        t for n in pages for _r, t in read_words(pymupdf.open("pdf", e05_pdfs.CASES[name][0]())[n]))
    texts = " ".join(doc[n].get_text() for n in pages).split()
    for word in e05_pdfs.EXPECTED[name]:
        assert word in texts, (name, word)
    if name == "repeated":
        assert texts.count("Total") == 2
    if name == "gray_png":
        assert "numéro" in texts and "réglé" in texts
    # each word of the layer lies on the word the OCR reads on the image
    for n in pages:
        ocr_words = read_words(doc[n])
        for r, t in layer(doc[n]):
            c = pymupdf.Point(center(r))
            assert any(t == t2 and c in r2 for r2, t2 in ocr_words), (name, t, r)


@pytest.mark.parametrize("name", list(e05_pdfs.CASES))
def test_layer_is_invisible_and_keeps_the_image(recognised, name):
    before = pymupdf.open("pdf", e05_pdfs.CASES[name][0]())
    after = pymupdf.open("pdf", recognised[name])
    for n in range(before.page_count):
        assert np.array_equal(render(before[n]), render(after[n])), (name, n)
        imgs_before, imgs_after = before[n].get_images(), after[n].get_images()
        assert len(imgs_before) == len(imgs_after) == 1
        xb, xa = imgs_before[0][0], imgs_after[0][0]
        assert xb == xa and before.xref_stream_raw(xb) == after.xref_stream_raw(xa)
    assert "pdfocr" not in inspect.getsource(ocr)


def test_recognise_leaves_text_and_empty_pages():
    document.open_bytes(e05_pdfs.mixed_pdf(), name="m.pdf")
    r = ocr.recognise()
    assert r["recognised"] == [0]
    # fix « OCR forcé » (2026-12-11): every page is read; the page of a program has nothing new,
    # the empty page nothing to read
    assert r["skipped"] == [{"page": 1, "reason": "text"}, {"page": 2, "reason": "empty"}]
    assert r["info"]["modified"] and r["info"]["undo_label"] == "Reconnaissance du texte"
    with document.locked() as doc:
        assert "Facture" in doc[0].get_text()
        assert doc[1].get_text().split() == ["Texte", "déjà", "présent"]
        assert doc[2].get_text() == ""


@pytest.mark.parametrize("build", [e05_pdfs.software_pdf, e05_pdfs.blank_pdf])
def test_nothing_to_recognise_changes_nothing(build):
    document.open_bytes(build(), name="n.pdf")
    with document.locked() as doc:
        data = doc.tobytes(no_new_id=True)
    rev = document.info()["revision"]
    r = ocr.recognise()
    assert r["recognised"] == [] and len(r["skipped"]) == 1
    info = document.info()
    assert info["revision"] == rev and not info["modified"] and not info["can_undo"]
    with document.locked() as doc:
        assert doc.tobytes(no_new_id=True) == data


def test_lock_is_free_while_a_page_is_read(monkeypatch):
    """Step 84 turned this test over: the lock held during the whole OCR made the page say that the
    document did not answer. A document changed meanwhile is refused (tests/test_e84_moteur.py)."""
    seen = []
    real = ocr._ocr_words

    def spy(self, *a, **k):
        result = []

        def take():  # an RLock is given back by the thread that took it
            result.append(document._lock.acquire(blocking=False))
            if result[0]:
                document._lock.release()

        t = threading.Thread(target=take)
        t.start()
        t.join()
        seen.append(result[0])
        return real(self, *a, **k)

    monkeypatch.setattr(ocr, "_ocr_words", spy)
    document.open_bytes(e05_pdfs.two_pages_pdf(), name="t.pdf")
    ocr.recognise()
    assert seen == [True, True]


def test_a4_page_at_300_dpi_within_15_seconds():
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    page.insert_font(fontname="F0", fontfile=e05_pdfs.ARIAL)
    for i in range(30):
        page.insert_text((60, 80 + 24 * i), f"Ligne {i} de la facture numéro {i * 7}, réglée hier.",
                         fontsize=12, fontname="F0")
    pix = page.get_pixmap(dpi=300, colorspace=pymupdf.csGRAY)
    scan = pymupdf.open()
    scan.new_page(width=595, height=842).insert_image(pymupdf.Rect(0, 0, 595, 842), pixmap=pix)
    document.open_bytes(scan.tobytes(), name="a4.pdf")
    t = time.monotonic()
    ocr.recognise()
    assert time.monotonic() - t < 15
    with document.locked() as d:
        assert "facture" in d[0].get_text()


def test_layer_font_writes_every_letter():
    """Accents, euro sign, oe and the typographic apostrophe read back as written."""
    doc = pymupdf.open("pdf", e05_pdfs.gray_png_pdf())
    page = doc[0]
    words = [(pymupdf.Rect(20, 150, 70, 162), "œuvre"), (pymupdf.Rect(80, 150, 110, 162), "12€"),
             (pymupdf.Rect(120, 150, 160, 162), "l’été"), (pymupdf.Rect(170, 150, 200, 162), "Ça")]
    ocr._write_layer(page, words)
    assert sorted(t for _r, t in layer(page)) == sorted(w for _r, w in words)


# ---- points 9 to 13: correct a word ----------------------------------------------------

@pytest.fixture(params=list(e05_pdfs.CASES))
def corrected(request, recognised):
    """A case corrected by NEW[name], with what the checks need from before."""
    name = request.param
    word, page_no, rect = open_recognised(recognised, name)
    with document.locked() as doc:
        page = doc[page_no]
        before = {
            "render": render(page),
            "layer": layer(page),
            "text": page.get_text(),
            "ocr_word": read_words(page, grown(rect, 2)),
            "image_words": image_words(doc, page),
        }
    result = fix(page_no, rect, NEW[name])
    return name, word, page_no, rect, before, result


def test_old_word_gone_new_word_once(corrected):
    name, word, page_no, rect, before, result = corrected
    new = NEW[name]
    old_rect = pymupdf.Rect(result["old"]["rect"])
    with document.locked() as doc:
        page = doc[page_no]
        # positive control: the OCR read the old word there before
        assert word in [t for _r, t in before["ocr_word"]]
        assert word not in [t for _r, t in read_words(page, grown(old_rect, 2))]
        assert word not in page.get_text(clip=old_rect)
        text = page.get_text()
        assert text.split().count(word) == before["text"].split().count(word) - 1
        assert text.split().count(new) == 1 and before["text"].split().count(new) == 0
        if name == "repeated":
            other = [r for r, t in before["layer"] if t == word and not r.intersects(old_rect)]
            assert len(other) == 1
            assert word in [t for _r, t in read_words(page, grown(other[0], 2))]
            assert any(t == word and abs(r.x0 - other[0].x0) < 0.1 for r, t in layer(page))
        assert result["info"]["modified"] and result["info"]["undo_label"] == "Correction du scan"


def test_old_word_gone_from_the_image(corrected):
    name, word, page_no, _rect, before, _result = corrected
    assert word in before["image_words"], before["image_words"]  # positive control
    with document.locked() as doc:
        # one occurrence less (the repeated word keeps its other one)
        assert image_words(doc, doc[page_no]).count(word) == before["image_words"].count(word) - 1


def test_paper_ink_height_and_left_edge(corrected):
    name, word, page_no, _rect, before, result = corrected
    new = NEW[name]
    erased = pymupdf.Rect(result["erased"])
    with document.locked() as doc:
        page = doc[page_no]
        after = render(page)
        new_rect = next(r for r, t in layer(page) if t == new)
        # paper: pixels of the erased rectangle away from the new letters
        i0, i1, j0, j1 = cells(page, erased)
        mask = np.zeros(after.shape[:2], dtype=bool)
        mask[i0:i1, j0:j1] = True
        k0, k1, l0, l1 = cells(page, grown(new_rect, 1))
        mask[k0:k1, l0:l1] = False
        assert mask.sum() > 20, "no paper left to measure in the erased rectangle"
        ring = np.zeros(mask.shape, dtype=bool)
        a0, a1, b0, b1 = cells(page, grown(erased, 3))
        ring[a0:a1, b0:b1] = True
        ring[i0:i1, j0:j1] = False
        paper = np.median(before["render"][ring], axis=0)
        inside = after[mask]
        assert (np.abs(inside - paper) <= 12).all(), (name, paper, inside.min(axis=0), inside.max(axis=0))
        if name == "beige_jpeg":
            assert paper.min() < 240  # the paper is not white, and was not painted white
        # ink colour: the colour of the new text is that of the darkest pixels of the old word
        span = next(s for b in page.get_text("dict")["blocks"] for line in b.get("lines", [])
                    for s in line["spans"] if new in s["text"])
        color = np.array(pymupdf.sRGB_to_rgb(span["color"]))
        old = before["render"][cells(page, result["old"]["rect"])[0]:cells(page, result["old"]["rect"])[1],
                               cells(page, result["old"]["rect"])[2]:cells(page, result["old"]["rect"])[3]]
        flat = old.reshape(-1, old.shape[-1])
        dark = flat[np.abs(flat - paper).max(axis=1) >= np.percentile(np.abs(flat - paper).max(axis=1), 97)]
        assert (np.abs(dark.mean(axis=0) - color) <= 40).all(), (color, dark.mean(axis=0))
        # height and left edge, read by a new OCR
        old_ocr = next(r for r, t in before["ocr_word"] if t == word)
        new_ocr = [r for r, t in read_words(page, grown(pymupdf.Rect(result["rect"]), 2)) if t == new]
        assert new_ocr, read_words(page, grown(pymupdf.Rect(result["rect"]), 2))
        shown_old = old_ocr * page.rotation_matrix
        shown_new = new_ocr[0] * page.rotation_matrix
        shown_old.normalize()
        shown_new.normalize()
        assert abs(shown_new.height - shown_old.height) <= 0.2 * shown_old.height, (shown_old, shown_new)
        assert abs(shown_new.x0 - shown_old.x0) <= 2, (shown_old, shown_new)


def test_neighbours_and_pixels_outside_unchanged(corrected):
    name, word, page_no, _rect, before, result = corrected
    with document.locked() as doc:
        page = doc[page_no]
        assert_rect_bounded(page, result, before["ocr_word"], word, NEW[name])
        after = render(page)
        keep = np.ones(after.shape[:2], dtype=bool)
        i0, i1, j0, j1 = cells(page, grown(result["rect"], 2))
        keep[i0:i1, j0:j1] = False
        assert np.array_equal(before["render"][keep], after[keep])
        old_rect = pymupdf.Rect(result["old"]["rect"])
        now = layer(page)
        for r, t in before["layer"]:
            if t == word and abs(r.x0 - old_rect.x0) < 0.1 and abs(r.y0 - old_rect.y0) < 0.1:
                continue
            assert any(t == t2 and all(abs(a - b) <= 0.1 for a, b in zip(r, r2)) for r2, t2 in now), t
        assert not list(page.annots())


# Every scan of point 1, "Annexe" of two_pages (no descender) included (B28 of step 23).
_EMPTY_CASES = list(e05_pdfs.CASES)


@pytest.mark.parametrize("name", _EMPTY_CASES)
def test_empty_text_erases_the_word(recognised, name):
    word, page_no, rect = open_recognised(recognised, name)
    with document.locked() as doc:
        before = render(doc[page_no])
        count = doc[page_no].get_text().split().count(word)
        in_image = image_words(doc, doc[page_no]).count(word)
        ocr_before = read_words(doc[page_no], grown(rect, 2))
    result = fix(page_no, rect, "")
    with document.locked() as doc:
        page = doc[page_no]
        assert_rect_bounded(page, result, ocr_before, word, "")
        assert page.get_text().split().count(word) == count - 1
        assert word not in [t for _r, t in read_words(page, grown(rect, 2))]
        assert image_words(doc, page).count(word) == in_image - 1
        assert pymupdf.Rect(result["rect"]) == pymupdf.Rect(result["erased"])
        after = render(page)
        keep = np.ones(after.shape[:2], dtype=bool)
        i0, i1, j0, j1 = cells(page, grown(result["rect"], 2))
        keep[i0:i1, j0:j1] = False
        assert np.array_equal(before[keep], after[keep])


@pytest.mark.parametrize("new", ["hier", "hiers"])
def test_new_text_holding_the_old_word(recognised, new):
    """The same word again, or a text holding it: the count checks allow for it."""
    open_recognised(recognised, "gray_png")
    with document.locked() as doc:
        rect = next(r for r, t in layer(doc[0]) if t == "hier")
    result = fix(0, rect, new)
    with document.locked() as doc:
        assert doc[0].get_text().split().count(new) == 1
        assert [t for _r, t in read_words(doc[0], grown(result["rect"], 2))] == [new]


def test_too_wide_text_is_reduced_then_refused(recognised):
    _word, page_no, _rect = open_recognised(recognised, "gray_png")
    with document.locked() as doc:
        facture = next(r for r, t in layer(doc[0]) if t == "Facture")
    r = fix(0, facture, "Factures")  # a little wider than the room up to "numéro"
    assert r["reduced"] and r["original_size"] / 2 <= r["size"] < r["original_size"]
    with document.locked() as doc:
        assert doc[0].get_text().split().count("Factures") == 1
        assert "numéro" in doc[0].get_text().split()
    document.undo()
    rev = document.info()["revision"]
    with document.locked() as doc:
        data = doc.tobytes(no_new_id=True)
    with pytest.raises(document.DocumentError) as e:
        fix(0, facture, "Facturations trimestrielles")
    assert e.value.code == "ocr_too_long" and e.value.extra["min_size"] > 0
    assert document.info()["revision"] == rev
    with document.locked() as doc:
        assert doc.tobytes(no_new_id=True) == data


# ---- points 15 and 16: undo, redo, save as -----------------------------------------------

def test_undo_redo_recognise_and_fix(tmp_path):
    document.open_bytes(e05_pdfs.gray_png_pdf(), name="g.pdf")
    ocr.recognise()
    with document.locked() as doc:
        assert "numéro" in doc[0].get_text()
    document.undo()
    with document.locked() as doc:
        assert doc[0].get_text() == ""
    document.redo()
    with document.locked() as doc:
        rect = next(r for r, t in layer(doc[0]) if t == "numéro")
    fix(0, rect, "créé")
    with document.locked() as doc:
        assert "numéro" not in image_words(doc, doc[0])
    info = document.undo()
    assert info["redo_label"] == "Correction du scan"
    with document.locked() as doc:
        assert "numéro" in doc[0].get_text().split() and "créé" not in doc[0].get_text()
        assert "numéro" in image_words(doc, doc[0])
    document.redo()
    with document.locked() as doc:
        assert "créé" in doc[0].get_text().split() and "numéro" not in doc[0].get_text().split()


@pytest.mark.parametrize("name", ["gray_png", "rotated"])
def test_save_as_then_reopen(recognised, name, tmp_path):
    word, page_no, rect = open_recognised(recognised, name)
    path = tmp_path / "ocr.pdf"
    document.save(str(path))
    with pymupdf.open(str(path)) as doc:
        assert sorted(t for _r, t in layer(doc[page_no])) == sorted(
            t for _r, t in layer(pymupdf.open("pdf", recognised[name])[page_no]))
    fix(page_no, rect, NEW[name])
    path2 = tmp_path / "fixed.pdf"
    document.save(str(path2))
    with pymupdf.open(str(path2)) as doc:
        page = doc[page_no]
        assert word not in page.get_text().split() and NEW[name] in page.get_text().split()
        assert word not in [t for _r, t in read_words(page, grown(rect, 2))]
        assert word not in image_words(doc, page)


# ---- point 17: inputs checked by the engine, codes ocr_... -----------------------------------

@pytest.mark.parametrize("path,body,code", [
    ("/api/ocr/locate", [1, 2], "ocr_bad_request"),
    ("/api/ocr/locate", {"page": "0", "point": [100, 45]}, "ocr_bad_request"),
    ("/api/ocr/locate", {"page": True, "point": [100, 45]}, "ocr_bad_request"),
    ("/api/ocr/locate", {"page": 9, "point": [100, 45]}, "ocr_no_such_page"),
    ("/api/ocr/locate", {"page": 0, "point": [100]}, "ocr_bad_request"),
    ("/api/ocr/locate", {"page": 0, "point": ["a", 1]}, "ocr_bad_request"),
    ("/api/ocr/locate", {"page": 0, "point": [290, 190]}, "ocr_no_word"),
    ("/api/ocr/recognise", [], "ocr_bad_request"),
    ("/api/ocr/fix", {"page": 0, "point": [110, 45], "text": "x" * 501, "revision": 0}, "ocr_text_too_long"),
    ("/api/ocr/fix", {"page": 0, "point": [110, 45], "text": "a\nb", "revision": 0}, "ocr_control_char"),
    ("/api/ocr/fix", {"page": 0, "point": [110, 45], "text": 5, "revision": 0}, "ocr_bad_request"),
    ("/api/ocr/fix", {"page": 0, "point": [110, 45], "text": "a"}, "ocr_bad_request"),
    ("/api/ocr/fix", {"page": 0, "point": [110, 45], "text": "a", "revision": 0}, "ocr_stale"),
])
def test_api_bounds(api, recognised, path, body, code):
    open_recognised(recognised, "gray_png")
    rev = document.info()["revision"]
    r = api(path, body)
    assert r.status_code >= 400 and r.json()["error"] == code, r.text
    assert document.info()["revision"] == rev and not document.info()["modified"]


def test_api_refuses_non_finite_points(api, recognised):
    open_recognised(recognised, "gray_png")
    for raw in (b'{"page": 0, "point": [NaN, 45]}', b'{"page": 0, "point": [1e400, 45]}'):
        r = api("/api/ocr/locate", content=raw)
        assert r.status_code == 422 and r.json()["error"] == "ocr_bad_request", raw


def test_api_page_not_recognised_and_glyph_missing(api, recognised):
    document.open_bytes(e05_pdfs.gray_png_pdf(), name="g.pdf")
    r = api("/api/ocr/locate", {"page": 0, "point": [100, 45]})
    assert r.status_code == 404 and r.json()["error"] == "ocr_not_recognised"
    document.close()
    _word, _p, rect = open_recognised(recognised, "gray_png")
    r = api("/api/ocr/fix", {"page": 0, "point": center(rect), "text": "\U0001F600",
                             "revision": document.info()["revision"]})
    assert r.status_code == 422 and r.json()["error"] == "ocr_glyph_missing"


def test_api_trusts_nothing_from_the_page(api, recognised):
    word, _p, rect = open_recognised(recognised, "beige_jpeg")
    r = api("/api/ocr/locate", {"page": 0, "point": center(rect)})
    assert r.status_code == 200 and r.json()["text"] == word
    r = api("/api/ocr/fix", {"page": 0, "point": center(rect), "text": "payée", "revision": document.info()["revision"],
                             "rect": [0, 0, 300, 200], "color": "#00ff00", "size": 60, "paper": "#000000"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["size"] < 30 and body["paper"] != "#000000" and body["ink"] != "#00ff00"
    assert pymupdf.Rect(body["erased"]).width < 60


# ---- B01: the step 04 tool on a scan word ---------------------------------------------

def test_scan_word_says_which_words_have_their_ink_in_an_image(api, recognised):
    """Invisible text over an image is a scan word; visible text, or text off the image, is not."""
    document.open_bytes(e05_pdfs.mixed_page_pdf(), name="m.pdf", discard=True)
    ocr.recognise()
    with document.locked() as doc:
        data = e05_pdfs.with_software_line(doc.tobytes(no_new_id=True))
    document.open_bytes(data, name="m.pdf", discard=True)
    with document.locked() as doc:
        words = layer(doc[0])
    at = {t: center(r) for r, t in words}
    assert ocr.scan_word(0, [at["numéro"]]) == {"scan": True, "words": 1}
    assert ocr.scan_word(0, [at["Facture"], at["2026"]]) == {"scan": True, "words": 3}
    assert ocr.scan_word(0, [at["ajoutée"]]) == {"scan": False, "words": 1}
    # off any word, a bad body, no such page: False, the step 04 tool says why
    assert ocr.scan_word(0, [[5, 250]])["scan"] is False
    assert ocr.scan_word(0, "x")["scan"] is False
    assert ocr.scan_word(7, [at["numéro"]])["scan"] is False
    # a word corrected by fix is drawn visible on erased pixels: back to step 04
    fix(0, next(r for r, t in words if t == "numéro"), "créé")
    with document.locked() as doc:
        new = next(r for r, t in layer(doc[0]) if t == "créé")
    assert ocr.scan_word(0, [center(new)]) == {"scan": False, "words": 1}
    r = api("/api/ocr/scan-word", {"page": 0, "points": [at["hier"]]})
    assert r.status_code == 200 and r.json() == {"scan": True, "words": 1}
    document.close()  # no document: False
    assert ocr.scan_word(0, [at["hier"]])["scan"] is False

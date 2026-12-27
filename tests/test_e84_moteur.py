"""Step 84, the engine: the reading of a scan leaves the server and the document free, and
``ocr.opening()`` says whether to propose the reading of the document just opened.
"""

from __future__ import annotations

import threading
import time

import pymupdf
import pytest

from app.engine import document, ocr, scanedit
from app.engine.document import DocumentError
from fixtures import e05_pdfs

R = pymupdf.Rect
WORDS = [(R(20, 20, 60, 32), "Total")]


@pytest.fixture(autouse=True)
def _closed():
    yield
    document.close()


@pytest.fixture
def tess(monkeypatch):
    folder = e05_pdfs.tessdata_dir()
    if folder is None:
        pytest.skip("no tessdata")
    monkeypatch.setenv(ocr.ENV, str(folder))


def dense_scan(pages: int = 1) -> bytes:
    """A4 pages full of small text, as one image each: about 3 s of OCR per page."""
    src = pymupdf.open()
    page = src.new_page()
    for i in range(48):
        page.insert_text((50, 60 + 15 * i), f"Le montant de la facture numero {i} reste a regler avant lundi", fontsize=11)
    pix = page.get_pixmap(dpi=200)
    doc = pymupdf.open()
    for _ in range(pages):
        doc.new_page().insert_image(page.rect, pixmap=pix)
    return doc.tobytes()


def _longest_gap(fn) -> float:
    """The longest time another thread of the server got no turn, while fn runs."""
    gaps, stop = [], threading.Event()

    def tick():
        last = time.monotonic()
        while not stop.is_set():
            time.sleep(0.02)
            now = time.monotonic()
            gaps.append(now - last)
            last = now

    thread = threading.Thread(target=tick)
    thread.start()
    try:
        fn()
    finally:
        stop.set()
        thread.join()
    return max(gaps)


def test_the_real_reading_never_holds_the_server(tess):
    document.open_bytes(dense_scan(2), name="scan.pdf")
    out = {}
    gap = _longest_gap(lambda: out.update(ocr.recognise()))
    assert out["recognised"] == [0, 1] and out["words"] > 500
    assert gap < 1.0, f"the server did not answer for {gap:.1f} s"


def test_the_real_conversion_reads_apart_too(tess, monkeypatch):
    document.open_bytes(dense_scan(1), name="scan.pdf")
    monkeypatch.setattr(ocr, "ocr_lines", lambda *a, **k: pytest.fail("the OCR ran in the server"))
    assert scanedit.convert(0, "page")["state"] == "done"


def test_the_words_read_apart_are_those_read_in_place(tess):
    with pymupdf.open("pdf", dense_scan(1)) as doc:
        doc[0].set_rotation(90)
        here = ocr.ocr_lines(doc[0], ocr._tessdata(), prepare=scanedit._without_rules)
        assert ocr.ocr_lines_apart(doc[0], ocr._tessdata(), prepare=scanedit._without_rules) == here


@pytest.fixture
def gate(monkeypatch):
    g = {"go": threading.Semaphore(0), "reached": threading.Semaphore(0)}

    def words(_page, _tessdata):
        g["reached"].release()
        assert g["go"].acquire(timeout=10)
        return list(WORDS)

    monkeypatch.setattr(ocr, "_tessdata", lambda: "fake")
    monkeypatch.setattr(ocr, "_ocr_words", words)
    return g


def _reading(gate):
    out = {}

    def run():
        try:
            out["result"] = ocr.recognise()
        except DocumentError as exc:
            out["error"] = exc.code

    thread = threading.Thread(target=run)
    thread.start()
    assert gate["reached"].acquire(timeout=10)
    return thread, out


def _answers(fn, seconds: float = 2.0) -> bool:
    thread = threading.Thread(target=fn, daemon=True)
    thread.start()
    thread.join(seconds)
    return not thread.is_alive()


def test_the_document_answers_while_a_page_is_read(gate):
    document.open_bytes(e05_pdfs.gray_png_pdf(), name="scan.pdf")
    thread, out = _reading(gate)
    try:
        assert _answers(lambda: document.render_png(0, 1.0)), "the page image waited for the OCR"
    finally:
        gate["go"].release()
        thread.join(10)
    assert out["result"]["recognised"] == [0]


def test_a_document_changed_during_the_reading_is_not_written(gate):
    document.open_bytes(e05_pdfs.gray_png_pdf(), name="scan.pdf")
    thread, out = _reading(gate)
    assert _answers(lambda: document.apply("turn", lambda d: d[0].set_rotation(90)))
    gate["go"].release()
    thread.join(10)
    assert out == {"error": "ocr_changed"}
    assert ocr.progress()["running"] is False
    with document.locked() as doc:
        assert not doc[0].get_text().strip()


def test_a_document_closed_during_the_reading_ends_it(gate):
    document.open_bytes(e05_pdfs.gray_png_pdf(), name="scan.pdf")
    thread, out = _reading(gate)
    assert _answers(document.close)
    gate["go"].release()
    thread.join(10)
    assert out == {"error": "ocr_changed"}


def test_a_save_during_the_reading_keeps_it(gate, tmp_path):
    document.open_bytes(e05_pdfs.gray_png_pdf(), name="scan.pdf")
    thread, out = _reading(gate)
    assert _answers(lambda: document.save(str(tmp_path / "copie.pdf")))
    gate["go"].release()
    thread.join(10)
    assert out["result"]["recognised"] == [0]
    assert document.info()["modified"] is True


# ---- the proposal at the opening -------------------------------------------------

def _pdf(*draw) -> bytes:
    doc = pymupdf.open()
    for fn in draw:
        fn(doc.new_page())
    return doc.tobytes()


def _nothing(_page):
    pass


def _text(page):
    page.insert_text((72, 72), "Bonjour")


def _image(page):
    page.insert_image(R(50, 50, 300, 300), stream=e05_pdfs._drawn(["Facture"]).tobytes("png"))


def _ruled(page):
    for y in range(80, 760, 20):
        page.draw_line((40, y), (550, y))


def _outlines(page):
    """Letters drawn as shapes, as « Microsoft Print to PDF » does."""
    x = 60
    for k in range(40):
        page.draw_bezier((x, 100), (x + 2, 90 - k % 7), (x + 5, 90), (x + 3 + k % 5, 100), color=None, fill=(0, 0, 0))
        x += 11


@pytest.mark.parametrize("draw, wanted", [
    ((_image, _image), True),
    ((_image, _nothing), True),
    ((_outlines,), True),
    ((_nothing,), False),
    ((_ruled,), False),
    ((_text,), False),
    ((_image, _image, _text), False),
], ids=["scan", "scan-and-blank", "outlines", "blank", "ruled", "text", "partly-scanned"])
def test_the_opening_proposes_only_a_document_without_any_text(draw, wanted):
    before = document.open_bytes(_pdf(*draw), name="a.pdf")
    answer = ocr.opening()
    assert answer == {"propose": wanted, "scan": answer["scan"], "revision": before["revision"]}
    assert document.info() == before


def test_the_opening_leaves_an_inherited_rotation_as_it_is():
    document.open_bytes(e05_pdfs.gray_png_pdf(), name="a.pdf")
    with document.locked() as doc:
        doc[0].set_rotation(90)
        kept = doc.xref_object(doc[0].xref)
    ocr.opening()
    with document.locked() as doc:
        assert doc.xref_object(doc[0].xref) == kept


def test_the_opening_does_not_hold_the_document(monkeypatch):
    document.open_bytes(_pdf(*[_image] * 200), name="a.pdf")
    t0 = time.monotonic()
    gap = _longest_gap(lambda: ocr.opening())
    assert gap < 0.5 and time.monotonic() - t0 < 10

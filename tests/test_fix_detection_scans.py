"""The search of the scanned pages on a page of thousands of small texts over a background.

A guide of 60 pages with a background image on each took 107 s to open (2026-12-17): its table of
contents draws each leader dot as a text of its own, and ``scanedit._letters`` compared every text
with every entry of the page, building a PyMuPDF rectangle each time, under the document lock.
"""

from __future__ import annotations

import random
import time

import pymupdf
import pytest

from app.engine import document, ocr, scanedit, textedit

BOUND = 2.0  # seconds; the page of DOTS texts took over 10 s before the fix, 0.05 s after
DOTS = 1500


def reference_letters(page: pymupdf.Page) -> tuple:
    """``scanedit._letters`` as it was before the fix, for a page without annotation nor field."""
    visible = hidden = 0
    shown = []
    for s in page.get_texttrace():
        n = sum(1 for c in s["chars"] if not textedit._is_space(chr(c[0])))
        if not n:
            continue
        if s["type"] == 3 or s["opacity"] == 0:
            hidden += n
        else:
            visible += n
            shown.append((s, n))
    log = page.get_bboxlog()
    masked = [pymupdf.Rect(i["bbox"]) for i in page.get_image_info() if i.get("has-mask")]

    def covered(centre) -> bool:
        last = max((k for k, (kind, r) in enumerate(log)
                    if kind in ocr._TEXT_ENTRIES and centre in pymupdf.Rect(r)), default=-1)
        return any(kind in ocr._IMAGE_ENTRIES and centre in pymupdf.Rect(r)
                   and not any(abs(m.x0 - r[0]) < 1 and abs(m.y0 - r[1]) < 1
                               and abs(m.x1 - r[2]) < 1 and abs(m.y1 - r[3]) < 1 for m in masked)
                   for kind, r in log[last + 1:])
    for s, n in shown:
        b = pymupdf.Rect(s["bbox"])
        if covered((b.tl + b.br) / 2):
            visible -= n
            hidden += n
    return visible, hidden


def _picture(alpha: bool = False) -> pymupdf.Pixmap:
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 8, 8), 1 if alpha else 0)
    pix.set_rect(pix.irect, (230, 230, 230) + ((120,) if alpha else ()))
    return pix


def contents_page(dots: int) -> pymupdf.Document:
    """A page-wide background, then ``dots`` letters, each a text of its own (a letter and no dot:
    the middle of the box of a dot falls out of its ink)."""
    doc = pymupdf.open()
    page = doc.new_page(width=612, height=792)
    page.insert_image(page.rect, pixmap=_picture(), keep_proportion=False)
    page.insert_text((20, 20), "Contents", fontsize=10)  # gives the page its font
    font = page.get_fonts()[0][4]
    ops = "\n".join(f"BT /{font} 8 Tf 1 0 0 1 {30 + (i % 100) * 5} {740 - (i // 100) * 12} Tm (n) Tj ET"
                    for i in range(dots))
    doc.update_stream(page.get_contents()[-1],
                      doc.xref_stream(page.get_contents()[-1]) + b"\nq\n" + ops.encode() + b"\nQ\n")
    return pymupdf.open("pdf", doc.tobytes())


def test_a_table_of_contents_of_leader_dots_over_a_background_is_read_at_once():
    page = contents_page(DOTS)[0]
    assert len(page.get_texttrace()) >= DOTS and scanedit._coverage(page) == 1.0
    start = time.perf_counter()
    assert scanedit.is_scanned(page) is False
    took = time.perf_counter() - start
    assert took < BOUND, f"{took:.1f} s for one page of {DOTS} texts"


@pytest.mark.parametrize("seed", range(40))
def test_the_count_of_letters_is_the_one_of_before(seed):
    """Texts and images, plain or with a mask, drawn at random over each other."""
    rnd = random.Random(seed)
    doc = pymupdf.open()
    page = doc.new_page(width=300, height=300)
    for _ in range(rnd.randint(4, 25)):
        x, y = rnd.uniform(5, 240), rnd.uniform(20, 290)
        kind = rnd.random()
        if kind < 0.6:
            page.insert_text((x, y), rnd.choice(["mot", "deux mots", "."]), fontsize=rnd.choice([8, 14, 30]),
                             render_mode=3 if kind < 0.1 else 0)
        else:
            box = page.rect if kind > 0.92 else pymupdf.Rect(x, y, x + rnd.uniform(5, 200), y + rnd.uniform(5, 90))
            page.insert_image(box, pixmap=_picture(kind > 0.8), keep_proportion=False)
    page = pymupdf.open("pdf", doc.tobytes())[0]
    assert scanedit._letters(page) == reference_letters(page)


def test_the_random_pages_hold_covered_and_open_letters():
    """The comparison above means something: text under an image, and text over one."""
    doc = pymupdf.open()
    page = doc.new_page(width=300, height=300)
    page.insert_text((20, 50), "dessous", fontsize=14)
    page.insert_image(page.rect, pixmap=_picture(), keep_proportion=False)
    page.insert_text((20, 150), "dessus", fontsize=14)
    page = pymupdf.open("pdf", doc.tobytes())[0]
    assert scanedit._letters(page) == reference_letters(page) == (6, 7)


# ---- page by page, in the background ---------------------------------------------------------

PAGES = 12
SLOW = 0.1  # s per page


@pytest.fixture
def slow_document(monkeypatch):
    """PAGES pages, one out of three a scan, each SLOW seconds to read; the order they are read in."""
    doc = pymupdf.open()
    for n in range(PAGES):
        page = doc.new_page(width=300, height=300)
        if n % 3 == 0:
            page.insert_image(page.rect, pixmap=_picture(), keep_proportion=False)
    document.open_bytes(doc.tobytes(), name="lent.pdf", discard=True)
    order, real = [], scanedit.is_scanned

    def slow(page):
        order.append(page.number)
        time.sleep(SLOW)
        return real(page)
    monkeypatch.setattr(scanedit, "is_scanned", slow)
    yield order
    document.close()
    if scanedit._reader is not None:
        scanedit._reader[1].join(5)


def _until_done(page_no=0) -> dict:
    end = time.monotonic() + 20
    while time.monotonic() < end:
        got = scanedit.analysis(page_no)
        if got["done"] == got["total"]:
            return got
    raise AssertionError("the analysis did not end")


def test_the_page_asked_for_is_read_first_and_the_others_follow(slow_document):
    first = scanedit.analysis(6)
    assert first["total"] == PAGES and 1 <= first["done"] < PAGES and 6 in first["pages"]
    last = _until_done(6)
    assert last["pages"] == scanedit.scanned()["pages"] == [0, 3, 6, 9]
    assert slow_document == [6, 7, 8, 9, 10, 11, 0, 1, 2, 3, 4, 5]  # each once


def test_the_document_answers_during_the_analysis(slow_document):
    scanedit.analysis(0)
    waits = []
    while len(slow_document) < PAGES - 1:
        start = time.perf_counter()
        document.render_png(5, 1.0)
        waits.append(time.perf_counter() - start)
        time.sleep(0.01)
    assert len(waits) >= 4 and max(waits) < 4 * SLOW, waits


def test_the_analysis_stops_with_the_document_it_reads(slow_document):
    scanedit.analysis(0)
    reader = scanedit._reader[1]
    document.close()
    reader.join(5)
    assert not reader.is_alive() and len(slow_document) < PAGES


def test_a_page_that_cannot_be_read_holds_back_no_other(monkeypatch, slow_document):
    def broken(page):
        if page.number == 3:
            raise RuntimeError("broken page")
        return page.number == 9
    monkeypatch.setattr(scanedit, "is_scanned", broken)
    assert _until_done()["pages"] == [9]


def test_a_page_out_of_the_document_is_refused(slow_document):
    with pytest.raises(document.DocumentError) as refusal:
        scanedit.analysis(PAGES)
    assert refusal.value.code == "scanedit_bad_request"

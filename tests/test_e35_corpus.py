"""Step 35, point 7 of the recipe: « Rendre le texte modifiable » measured on a corpus of scans.

The corpus (tests/fixtures/e35_pdfs.py): a typewritten letter, an invoice with a table and a
photo, two columns, the letter scanned at 150 dpi and the letter tilted by 1 degree; then the
first page of each PDF file of the human (``echantillons/exemples-word``, ignored by git: those
tests are skipped without them) turned into a scan at 150 and 300 dpi.

Measures, written in ``MEASURES`` and printed (``-s``) for the card of the step:

* the rate of right words: the words of the converted page, in reading order, matched in
  order against the true words (``difflib``), over the number of true words;
* the gap of each line: from the start of its true baseline to the start of the baseline of
  the converted line that reads it (first letter of its first word), in points;
* the time per page.

Bars: at least 95 % of right words on each corpus scan at 300 dpi (the recipe), and each line
of the corpus within 2 points of its place. The files of the human stay what the fix of
2026-11-25 made them: no page of theirs is a scanned page.
"""

from __future__ import annotations

import difflib
import time

import pymupdf
import pytest

from app.engine import document, ocr, scanedit, textedit
from fixtures import e05_pdfs, e35_pdfs

MEASURES: dict = {}


@pytest.fixture(autouse=True)
def languages(monkeypatch):
    found = e05_pdfs.tessdata_dir()
    assert found is not None, "no tessdata folder with fra and eng above tests/"
    monkeypatch.setenv(ocr.ENV, str(found))
    yield
    document.close()


def converted(data: bytes, name: str) -> tuple:
    """(the converted document, the job description, seconds per page)."""
    document.close()
    document.open_bytes(data, name=name + ".pdf")
    t0 = time.monotonic()
    job = scanedit.convert(scope="all")
    seconds = time.monotonic() - t0
    assert job["state"] == "done", job
    with document.locked() as doc:
        out = pymupdf.open("pdf", doc.tobytes())
    return out, job, seconds / max(job["total"], 1)


QUOTES = str.maketrans({"’": "'", "‘": "'", "“": '"', "”": '"'})


def same(word: str) -> str:
    """A word as compared: typographic and straight quotes are the same sign."""
    return word.strip().translate(QUOTES)


def page_words(page: pymupdf.Page) -> list:
    return [same(w[4]) for w in textedit._text(page, "words")]


def right_words(found: list, truth: list) -> float:
    norm = [same(w) for w in truth]
    m = difflib.SequenceMatcher(a=norm, b=found, autojunk=False)
    return sum(b.size for b in m.get_matching_blocks()) / max(len(norm), 1)


def right_words_any_order(found: list, truth: list) -> float:
    """The same rate, the order of reading left aside (a layout read in another order)."""
    left = {}
    for w in found:
        left[w] = left.get(w, 0) + 1
    hits = 0
    for w in truth:
        if left.get(same(w), 0):
            left[same(w)] -= 1
            hits += 1
    return hits / max(len(truth), 1)


def line_starts(page: pymupdf.Page) -> list:
    """(text, origin of its first letter) of each visible line, displayed coordinates."""
    space = textedit.page_space(page)
    out = []
    for block in textedit._text(page, "rawdict")["blocks"]:
        for line in block.get("lines", []):
            chars = [c for s in line["spans"] for c in s["chars"]]
            text = "".join(c["c"] for c in chars).strip()
            first = next((c for c in chars if not c["c"].isspace()), None)
            if first is not None:
                out.append((text, pymupdf.Point(first["origin"]) * space.to_shown))
    return out


def line_gaps(page: pymupdf.Page, truth: list) -> list:
    """For each true line, the distance (points) to the start of the line that reads it."""
    starts = line_starts(page)
    gaps = []
    for text, (x, y) in truth:
        first = text.split()[0]
        cands = [p for t, p in starts if t.split() and t.split()[0] == first]
        if not cands:
            gaps.append((text, None))
            continue
        gaps.append((text, min(abs(p - pymupdf.Point(x, y)) for p in cands)))
    return gaps


@pytest.mark.parametrize("name", list(e35_pdfs.CORPUS))
def test_corpus_scan(name):
    scan = e35_pdfs.CORPUS[name]()
    doc, job, seconds = converted(scan.data, scan.name)
    page = doc[0]
    rate = right_words(page_words(page), scan.words)
    gaps = line_gaps(page, scan.lines)
    worst = max((g for _t, g in gaps if g is not None), default=0.0)
    missing = [t for t, g in gaps if g is None]
    MEASURES[name] = {"words": round(rate * 100, 1), "worst_line_gap": round(worst, 2),
                      "lines_missing": len(missing), "seconds_per_page": round(seconds, 2),
                      "low": job["low"], "converted": job["converted"]}
    print(f"\nMEASURE {name}: {MEASURES[name]}")
    if scan.dpi >= 300:
        assert rate >= 0.95, (name, rate)
    assert not missing, missing
    assert worst <= 2.0, [g for g in gaps if g[1] is not None and g[1] > 2.0]


def test_photo_of_the_invoice_is_left_intact():
    """Point 4: the photo of the invoice is no word: nothing of it is converted or erased."""
    scan = e35_pdfs.invoice(300)
    doc, _job, _s = converted(scan.data, scan.name)
    photo = pymupdf.Rect(400, 60, 530, 150)
    before = pymupdf.open("pdf", scan.data)[0].get_pixmap(clip=photo, dpi=144)
    after = doc[0].get_pixmap(clip=photo, dpi=144)
    assert before.samples == after.samples
    # no visible text written over it (an invisible reading of the OCR may stay there)
    assert not [s for s in doc[0].get_texttrace()
                if s["type"] != 3 and s["opacity"] > 0 and pymupdf.Rect(s["bbox"]).intersects(photo)]


def test_samples_of_the_human_are_no_scans():
    """Point 7: the fix of 2026-11-25 holds, no page of the Word PDF files is a scanned page."""
    paths = e35_pdfs.samples()
    if not paths:
        pytest.skip("echantillons/exemples-word absent (ignored by git)")
    for path in paths:
        document.close()
        with open(path, "rb") as fh:
            document.open_bytes(fh.read(), name="x.pdf")
        assert scanedit.scanned()["pages"] == [], path


@pytest.mark.parametrize("dpi", [150, 300])
def test_samples_turned_into_scans(dpi):
    """Point 7: the first page of each file of the human, turned into a scan, converted.

    Pilot, 2026-11-25 (B01): the bar of 95 % holds for the corpus above; here the rates are
    measured and written in the card, and one rule holds: the converted page never holds fewer
    right words than the OCR alone reads (a word left in the image keeps its reading, invisible),
    within ``OCR_SLACK``: a sign that the extraction glues to the word next to it."""
    cases = e35_pdfs.synth_scans(dpi)
    if not cases:
        pytest.skip("echantillons/exemples-word absent (ignored by git)")
    tessdata = str(e05_pdfs.tessdata_dir())
    for name, data, truth in cases:
        alone = [same(t) for _r, t, _l in ocr.ocr_lines(pymupdf.open("pdf", data)[0], tessdata,
                                                         prepare=scanedit._without_rules)]
        ocr_rate = right_words_any_order(alone, truth[0])
        doc, job, seconds = converted(data, name)
        assert job["skipped"] == [], (name, job["skipped"])
        rate = right_words(page_words(doc[0]), truth[0])
        loose = right_words_any_order(page_words(doc[0]), truth[0])
        MEASURES[name] = {"words": round(rate * 100, 1), "words_any_order": round(loose * 100, 1),
                          "ocr_alone": round(ocr_rate * 100, 1), "seconds_per_page": round(seconds, 2),
                          "low": job["low"], "converted": job["converted"]}
        print(f"\nMEASURE {name}: {MEASURES[name]}")
        assert loose >= ocr_rate - OCR_SLACK, (name, loose, ocr_rate)


OCR_SLACK = 0.015

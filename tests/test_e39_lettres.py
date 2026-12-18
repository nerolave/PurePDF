"""Step 39, points 10 and 11: « Modifier la ligne » judges each letter of the page once.

The reference is the code of commit 1dab332 (``fixtures.e39_pdfs.ref_scan_test``, with its own
copy of ``ocr._inkless``): ``richtext.analyze`` run with it in place of ``richtext._scan_test`` is
the reply the new code must give, page by page, on the corpus of point 10 and on the PDF files
of the human (skipped when ``echantillons`` is absent, it is ignored by git).
"""

from __future__ import annotations

import os
import statistics
import time
from collections import Counter

import pytest

from app.engine import document, ocr, richtext
from fixtures import e39_pdfs as f


@pytest.fixture(autouse=True)
def closed():
    yield
    document.close()


def reference_analyze(monkeypatch, page_no: int) -> dict:
    with monkeypatch.context() as m:
        m.setattr(richtext, "_scan_test", f.ref_scan_test)
        return richtext.analyze(page_no)


def _same_on_every_page(monkeypatch) -> int:
    count = document.info()["page_count"]
    differ = [n for n in range(count) if richtext.analyze(n) != reference_analyze(monkeypatch, n)]
    assert differ == [], f"pages whose reply differs from the reference: {differ}"
    return count


@pytest.mark.parametrize("name", sorted(f.CORPUS))
def test_analyze_equals_the_reference_on_the_corpus(monkeypatch, name):
    document.open_bytes(f.CORPUS[name](), name=name + ".pdf", discard=True)
    _same_on_every_page(monkeypatch)


def test_the_corpus_holds_every_kind_of_block(monkeypatch):
    """The corpus is no corpus of one answer: it has blocks of a scan, blocks that keep words in
    the image, and blocks of text with its own ink over an image."""
    kinds = Counter()
    for name, build in f.CORPUS.items():
        document.open_bytes(build(), name=name + ".pdf", discard=True)
        for block in richtext.analyze(0)["blocks"]:
            kinds["scan" if block["scan"] else "kept" if block["kept_in_image"] else "own"] += 1
    assert kinds["scan"] and kinds["kept"] and kinds["own"], kinds


@pytest.mark.parametrize("path", f.human_files() or [None], ids=lambda p: os.path.basename(p) if p else "absent")
def test_analyze_equals_the_reference_on_the_files_of_the_human(monkeypatch, path):
    if path is None:
        pytest.skip("echantillons/liens and echantillons/exemples-word absent (ignored by git)")
    document.open_path(path, discard=True)
    _same_on_every_page(monkeypatch)


def test_each_letter_is_judged_once_at_most(monkeypatch):
    """The test of a letter left in the image (``ocr._inkless``) is asked once per letter."""
    asked: Counter = Counter()
    real = ocr._inkless

    def counting(page):
        inkless = real(page)

        def judge(char, centre):
            asked[(char["origin"], char["c"], tuple(char["bbox"]))] += 1
            return inkless(char, centre)
        return judge

    monkeypatch.setattr(ocr, "_inkless", counting)
    for name in ("many_images", "mixed_converted", "ocr_layer"):
        document.open_bytes(f.CORPUS[name](), name=name + ".pdf", discard=True)
        asked.clear()
        richtext.analyze(0)
        assert asked, name
        assert max(asked.values()) == 1, (name, asked.most_common(3))


def test_a_rich_page_takes_a_fifth_of_the_time_of_the_reference(monkeypatch):
    document.open_bytes(f.many_images(), name="many.pdf", discard=True)
    with document.locked() as doc:
        page = doc[0]
        assert len(page.get_image_info()) >= 20
        letters = sum(1 for s in page.get_texttrace() for c in s["chars"] if chr(c[0]).strip())
        assert letters >= 1500, letters
    old, new = [], []
    for _ in range(3):
        t = time.perf_counter()
        ref = reference_analyze(monkeypatch, 0)
        old.append(time.perf_counter() - t)
        t = time.perf_counter()
        got = richtext.analyze(0)
        new.append(time.perf_counter() - t)
        assert got == ref
    assert statistics.median(new) * 5 <= statistics.median(old), (old, new)

"""Step 39, point 13: the search of the scanned pages.

``scanedit._coverage`` and ``scanedit.is_scanned`` give exactly the values of the reference (code
of commit 1dab332, ``fixtures.e39_pdfs.ref_coverage`` and ``ref_is_scanned``) on every page of the
corpus of point 10 and of the PDF files of the human (skipped when absent, ignored by git); on a
document of 20 pages of at least 20 images each, ``scanedit.scanned()`` takes a third of the time
of the reference at most, both measured one after the other in this test (median of 3).
"""

from __future__ import annotations

import os
import statistics
import time

import pytest

from app.engine import document, scanedit
from fixtures import e39_pdfs as f


@pytest.fixture(autouse=True)
def closed():
    yield
    scanedit._cache.clear()
    document.close()


def _same_on_every_page() -> list:
    with document.locked() as doc:
        got = [(p.number, scanedit._coverage(p), scanedit.is_scanned(p)) for p in doc]
        ref = [(p.number, f.ref_coverage(p), f.ref_is_scanned(p)) for p in doc]
    assert got == ref
    return got


@pytest.mark.parametrize("name", sorted(f.CORPUS))
def test_coverage_and_answer_equal_the_reference_on_the_corpus(name):
    document.open_bytes(f.CORPUS[name](), name=name + ".pdf", discard=True)
    _same_on_every_page()


def test_the_corpus_holds_both_answers():
    answers, shares = set(), set()
    for name, build in [*f.CORPUS.items(), ("search", f.search_document)]:
        document.open_bytes(build(), name=name + ".pdf", discard=True)
        for _n, share, scanned in _same_on_every_page():
            answers.add(scanned)
            shares.add(share)
    assert answers == {True, False}
    assert len(shares) >= 4 and any(0 < s < scanedit.COVERAGE for s in shares), shares


@pytest.mark.parametrize("path", f.human_files() or [None], ids=lambda p: os.path.basename(p) if p else "absent")
def test_coverage_and_answer_equal_the_reference_on_the_files_of_the_human(path):
    if path is None:
        pytest.skip("echantillons/liens and echantillons/exemples-word absent (ignored by git)")
    document.open_path(path, discard=True)
    _same_on_every_page()


def test_the_search_takes_a_third_of_the_time_of_the_reference(monkeypatch):
    document.open_bytes(f.search_document(), name="search.pdf", discard=True)
    with document.locked() as doc:
        assert doc.page_count == 20
        assert all(len(p.get_image_info()) >= 20 for p in doc)
    old, new = [], []
    for _ in range(3):
        scanedit._cache.clear()
        with monkeypatch.context() as m:
            m.setattr(scanedit, "_coverage", f.ref_coverage)
            t = time.perf_counter()
            ref = scanedit.scanned()
            old.append(time.perf_counter() - t)
        scanedit._cache.clear()
        t = time.perf_counter()
        got = scanedit.scanned()
        new.append(time.perf_counter() - t)
        assert got == ref and got["pages"] == [4, 9, 14, 19]
    assert statistics.median(new) * 3 <= statistics.median(old), (old, new)

"""Step 49, the engine of the search (app/engine/recherche.py) without any page (recette 49,
points 2, 4, 5 and 6)."""

from __future__ import annotations

import contextlib
import threading
import time

import pymupdf
import pytest

from app.engine import document, recherche, selection
from app.engine.document import DocumentError
from fixtures import e49_pdfs as F


def _all(query, case=False):
    """Every hit of a search led to its end, and the pages without text."""
    r = recherche.find(query, case)
    hits, textless = list(r["hits"]), list(r["textless"])
    while r["next"] is not None:
        r = recherche.find(query, case, r["revision"], r["next"], r["search"])
        assert not r["abandoned"]
        hits += r["hits"]
        textless += r["textless"]
    return hits, textless


@pytest.fixture
def mixed():
    document.open_bytes(F.mixed(), "mixed.pdf")


@pytest.fixture
def long_doc():
    document.open_bytes(F.long_doc(), "long.pdf")


def test_case_and_accents_ignored_by_default(mixed):
    assert len(_all("resume")[0]) == 2
    assert len(_all("RÉSUMÉ")[0]) == 2
    assert len(_all("eleve")[0]) == 2
    assert len(_all("café")[0]) == 2
    assert len(_all("Café", case=True)[0]) == 1
    assert len(_all("cafe", case=True)[0]) == 1      # accents stay ignored
    assert _all("CAFÉ", case=True)[0] == []
    assert len(_all("le   résumé")[0]) == 2           # a run of words, blanks folded


def test_a_word_cut_by_a_hyphen_at_the_end_of_a_line_is_found(mixed):
    hits = _all("document")[0]
    assert len(hits) == 2
    cut = [h for h in hits if len(h["rects"]) == 2]
    assert len(cut) == 1, hits                        # one rectangle per line
    top, bottom = cut[0]["rects"]
    assert bottom[1] > top[3] - 1
    assert len(_all("porte-monnaie")[0]) == 1          # a hyphen inside a line stays
    assert _all("portemonnaie")[0] == []
    assert _all("docu-")[0] == []


def test_rectangles_are_on_the_displayed_turned_page(mixed):
    hits = _all("girafe")[0]
    assert [h["page"] for h in hits] == [1]
    with document.locked() as doc:
        p = doc[1]
        assert p.rotation == 90
        want = p.search_for("girafe")[0] * p.rotation_matrix
    want.normalize()
    got = hits[0]["rects"][0]
    assert all(abs(a - b) < 1.5 for a, b in zip(got, (want.x0, want.y0, want.x1, want.y1))), (got, want)
    assert got[2] <= p.rect.width + 0.5     # on the page shown (842 wide once turned)


def test_a_searchable_scan_is_searched_and_pages_without_text_are_counted(mixed):
    hits, textless = _all("facture scannée")
    assert [h["page"] for h in hits] == [2]
    assert textless == [3, 4]
    assert _all("")[1] == [3, 4]          # told even without a query


def test_a_page_read_by_the_selection_is_searched_without_a_new_ocr(mixed, monkeypatch):
    """A page without text is searched in what the selection read of it (selection._text_page),
    and nothing else: the reading itself is never asked."""
    read = pymupdf.open()
    page = read.new_page(width=595, height=842)
    page.insert_text((60, 120), "Lettre lue par la reconnaissance", fontsize=14, render_mode=3)
    calls = []

    def text_page(doc, n):
        calls.append(n)
        return page if n == 3 else doc[n]

    monkeypatch.setattr(selection, "_text_page", text_page)
    monkeypatch.setattr(selection, "read_scan", lambda *a, **k: pytest.fail("an OCR was started"))
    hits, textless = _all("lettre lue")
    assert [h["page"] for h in hits] == [3]
    assert textless == [4]
    assert sorted(set(calls)) == [3, 4]


def test_the_search_changes_neither_the_revision_nor_the_state_modified(mixed):
    before = document.info()
    with document.locked() as doc:
        contents = [doc[n].read_contents() for n in range(doc.page_count)]
    _all("résumé")
    after = document.info()
    assert after["revision"] == before["revision"]
    assert after["modified"] is False and after["can_undo"] is False
    with document.locked() as doc:
        assert [doc[n].read_contents() for n in range(doc.page_count)] == contents


def test_another_revision_is_refused_and_an_operation_is_searched_anew(mixed):
    r = recherche.find("girafe")
    document.apply("rotate", lambda d: d[1].set_rotation(0), label="Tourner")
    with pytest.raises(DocumentError) as e:
        recherche.find("girafe", False, r["revision"], 0, None)
    assert e.value.code == "stale_revision"
    hits = _all("girafe")[0]
    with document.locked() as doc:
        want = doc[1].search_for("girafe")[0]
    assert abs(hits[0]["rects"][0][0] - want.x0) < 1.5


def test_a_new_search_abandons_the_one_before(long_doc):
    first = recherche.find("aiguille")
    assert first["next"] is not None
    second = recherche.find("foin")
    late = recherche.find("aiguille", False, first["revision"], first["next"], first["search"])
    assert late["abandoned"] is True
    goes_on = recherche.find("foin", False, second["revision"], second["next"], second["search"])
    assert goes_on["abandoned"] is False


def test_a_running_search_stops_when_a_new_one_starts(long_doc, monkeypatch):
    monkeypatch.setattr(recherche, "BUDGET", 600)
    real = recherche._page_text
    other = threading.Thread(target=lambda: recherche.find("foin"))
    seen = []

    def slow(doc, n):
        if threading.current_thread() is other:
            return real(doc, n)
        seen.append(n)
        if n == 3:
            start = recherche._latest
            other.start()                      # it takes its number before it waits for the lock
            deadline = time.monotonic() + 10
            while recherche._latest == start and time.monotonic() < deadline:
                time.sleep(0.01)
        return real(doc, n)

    monkeypatch.setattr(recherche, "_page_text", slow)
    r = recherche.find("aiguille")
    other.join(10)
    assert r["abandoned"] is True
    assert max(seen[: seen.index(3) + 1]) == 3 and len([n for n in seen if n > 3]) <= 1


def test_300_pages_first_answer_quick(long_doc):
    # point 5 sets two seconds for the first answer; a call works BUDGET (0.25 s) and one page
    began = time.monotonic()
    r = recherche.find("aiguille")
    assert time.monotonic() - began < 2.0
    assert r["next"] is not None and r["next"] > 0
    assert [h["page"] for h in _all("aiguille")[0]] == list(F.NEEDLE_PAGES)


class _Clock:
    """A clock of recherche that moves by 0.1 s at each reading: a call reads three pages."""

    def __init__(self):
        self.now = 0.0

    def monotonic(self):
        self.now += 0.1
        return self.now


def test_a_call_reads_a_bounded_number_of_pages(long_doc, monkeypatch):
    monkeypatch.setattr(recherche, "time", _Clock())
    r = recherche.find("aiguille")
    assert (r["start"], r["next"]) == (0, 3)
    r = recherche.find("aiguille", False, r["revision"], r["next"], r["search"])
    assert (r["start"], r["next"]) == (3, 6)


def test_another_call_is_served_between_two_pages_and_waits_during_one(long_doc, monkeypatch):
    """The lock is held for one page at a time: a call of the page (document.info) asked while a
    page is read waits for it, and is served before the next page is read."""
    searcher = threading.current_thread()
    real_locked, real_text = recherche.document.locked, recherche._page_text
    log = []          # (page, waited while the page was read, served before the next page)
    pending = []

    def ask():
        t = threading.Thread(target=document.info)
        t.start()
        return t

    def text(doc, n):
        if threading.current_thread() is searcher and n < 5:
            t = ask()
            t.join(0.2)
            pending.append((n, t.is_alive(), t))
        return real_text(doc, n)

    @contextlib.contextmanager
    def locked():
        with real_locked() as doc:
            yield doc
        if threading.current_thread() is searcher and pending:
            n, waited, t = pending.pop()
            t.join(10)
            log.append((n, waited, not t.is_alive()))

    monkeypatch.setattr(recherche.document, "locked", locked)
    monkeypatch.setattr(recherche, "_page_text", text)
    monkeypatch.setattr(recherche, "time", _Clock())   # five pages in the call at least: none cut
    monkeypatch.setattr(recherche, "BUDGET", 1.0)
    recherche.find("aiguille")
    assert log == [(n, True, True) for n in range(5)], log


def test_invalid_inputs_are_coded_errors(mixed):
    for kwargs in ({"query": 3}, {"query": "x" * 501}, {"query": "a", "start": "1"},
                   {"query": "a", "start": 99}):
        with pytest.raises(DocumentError):
            recherche.find(**kwargs)


def test_the_route_answers_under_the_token(monkeypatch, tmp_path, make_server):
    import json
    import urllib.error
    import urllib.parse
    import urllib.request

    monkeypatch.setenv("EDITEUR_PDF_PREFERENCES", str(tmp_path / "preferences.json"))
    server = make_server()
    document.open_bytes(F.mixed(), "mixed.pdf")
    url = server.url + "/api/recherche?" + urllib.parse.urlencode({"q": "girafe"})
    with urllib.request.urlopen(urllib.request.Request(url, headers=server.headers())) as reply:
        assert [h["page"] for h in json.loads(reply.read())["hits"]] == [1]
    with pytest.raises(urllib.error.HTTPError) as refused:
        urllib.request.urlopen(url)
    assert refused.value.code in (401, 403)

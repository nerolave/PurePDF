"""Step 38, engine and API of the links and bookmarks: points 1 to 4, 6 and 9 of the recipe.

Each link and bookmark of the corpus (tests/fixtures/e38_pdfs.py) is read by the engine and
compared with what its raw PDF object says; the PDF of the human (echantillons/liens/*.pdf,
ignored by git) is compared with what PyMuPDF reads of it. The opening of an address goes
through ``app.engine.liens._open_external``, replaced here by a record (a declared substitution,
recipe point 9). This file is part of the negative control of the step: without
``app/engine/liens.py`` it fails at import, it never skips.
"""

from __future__ import annotations

from pathlib import Path

import httpx
import pymupdf
import pytest

from app.engine import document, liens
from fixtures import e38_pdfs

SAMPLES = Path(__file__).resolve().parents[1]
SAMPLES = next((p / "echantillons" / "liens" for p in [SAMPLES, *SAMPLES.parents]
                if (p / "echantillons" / "liens").is_dir()), SAMPLES / "echantillons" / "liens")


@pytest.fixture
def corpus(tmp_path):
    path = e38_pdfs.liens_pdf(tmp_path / "docs")
    document.open_path(str(path))
    return path


@pytest.fixture
def opened(monkeypatch):
    calls = []
    monkeypatch.setattr(liens, "_open_external", calls.append)
    return calls


def _close(a, b, tol=0.01):
    if a is None or b is None:
        return a is b
    return abs(a - b) <= tol


def _matches(got: dict, expect: dict) -> list[str]:
    bad = []
    for k, v in expect.items():
        g = got.get(k)
        if isinstance(v, list):
            if not (isinstance(g, list) and len(g) == len(v) and all(_close(x, y) for x, y in zip(g, v))):
                bad.append(f"{k}: {g!r} != {v!r}")
        elif isinstance(v, float):
            if not (isinstance(g, (int, float)) and _close(g, v)):
                bad.append(f"{k}: {g!r} != {v!r}")
        elif g != v:
            bad.append(f"{k}: {g!r} != {v!r}")
    return bad


def test_every_link_of_the_corpus_reads_as_its_pdf_says(corpus):
    got = liens.page_links(0)
    assert got["page"] == 0 and got["revision"] == document.info()["revision"]
    assert [l["id"] for l in got["links"]] == list(range(len(e38_pdfs.LINKS)))
    errors = []
    for (key, rect, _action, expect), link in zip(e38_pdfs.LINKS, got["links"]):
        # page 1 is neither turned nor cropped: the displayed rectangle is the PDF one, flipped
        want = [rect[0], e38_pdfs.H - rect[3], rect[2], e38_pdfs.H - rect[1]]
        if not all(_close(a, b) for a, b in zip(link["rect"], want)):
            errors.append(f"{key} rect {link['rect']} != {want}")
        for e in _matches(link, expect):
            errors.append(f"{key} {e}")
    assert not errors, "\n".join(errors)


def test_other_pdf_is_found_next_to_the_document(corpus):
    links = {e38_pdfs.LINKS[l["id"]][0]: l for l in liens.page_links(0)["links"]}
    assert Path(links["gotor"]["path"]) == corpus.parent / "autre.pdf"
    assert Path(links["gotor_absent"]["path"]) == corpus.parent / "absent.pdf"
    assert links["gotor_absent"]["exists"] is False


def test_other_pdf_of_a_document_without_file_has_no_path(tmp_path):
    path = e38_pdfs.liens_pdf(tmp_path)
    document.open_bytes(path.read_bytes(), name="liens.pdf")
    links = {e38_pdfs.LINKS[l["id"]][0]: l for l in liens.page_links(0)["links"]}
    assert links["gotor"]["path"] is None and links["gotor"]["exists"] is False


def test_links_of_a_turned_and_of_a_cropped_page_are_on_the_displayed_page(corpus):
    # page 3 turned by 90: PDF rect [100 400 200 450] of a 400 x 600 page shows at x 400..450
    turned = liens.page_links(2)["links"]
    assert len(turned) == 1 and [round(v) for v in turned[0]["rect"]] == [400, 100, 450, 200]
    # page 4 cropped from (50, 60): the same rect shows shifted
    cropped = liens.page_links(3)["links"]
    assert [round(v) for v in cropped[0]["rect"]] == [50, 110, 150, 160]
    assert turned[0]["kind"] == cropped[0]["kind"] == "page" and turned[0]["page"] == 0


def test_bookmarks_three_levels_folded_state_and_targets(corpus):
    got = liens.outline()
    items = got["items"]
    assert [(i["level"], i["title"]) for i in items] == [(l, t) for l, t, _e, _o in e38_pdfs.BOOKMARKS]
    errors = []
    for item, (_level, title, expect, opened) in zip(items, e38_pdfs.BOOKMARKS):
        if item["open"] != opened:
            errors.append(f"{title} open {item['open']} != {opened}")
        for e in _matches(item["target"], expect):
            errors.append(f"{title} {e}")
    assert not errors, "\n".join(errors)


def test_a_document_without_bookmark_has_none(tmp_path):
    document.open_bytes(e38_pdfs.no_bookmark_pdf(), name="sans.pdf")
    assert liens.outline()["items"] == []
    assert liens.page_links(0)["links"] == []


def test_stale_revision_and_missing_page_are_refused(corpus):
    rev = document.info()["revision"]
    with pytest.raises(document.DocumentError) as e:
        liens.page_links(0, rev + 1)
    assert e.value.code == "liens_stale"
    for bad in (-1, 6, "0", True):
        with pytest.raises(document.DocumentError) as e:
            liens.page_links(bad)
        assert e.value.code == "liens_no_such_page"


def test_open_uri_reads_the_address_from_the_document(corpus, opened):
    links = {e38_pdfs.LINKS[l["id"]][0]: l["id"] for l in liens.page_links(0)["links"]}
    assert liens.open_uri({"page": 0, "link": links["uri"]}, document.info()["revision"]) == {"opened": "https://exemple.org/page?x=1&y=2"}
    liens.open_uri({"page": 0, "link": links["mailto"]}, document.info()["revision"])
    liens.open_uri({"bookmark": 6}, document.info()["revision"])
    assert opened == ["https://exemple.org/page?x=1&y=2", "mailto:quelqu.un@exemple.org", "https://exemple.org/"]


@pytest.mark.parametrize("key, code", [
    ("javascript_uri", "liens_refused_scheme"), ("file_uri", "liens_refused_scheme"),
    ("launch", "liens_not_uri"), ("launch_win", "liens_not_uri"), ("javascript", "liens_not_uri"),
    ("xyz", "liens_not_uri"), ("gotor", "liens_not_uri"), ("missing_name", "liens_not_uri"),
])
def test_open_uri_never_opens_anything_else(corpus, opened, key, code):
    n = [k for k, *_ in e38_pdfs.LINKS].index(key)
    with pytest.raises(document.DocumentError) as e:
        liens.open_uri({"page": 0, "link": n}, document.info()["revision"])
    assert e.value.code == code
    assert opened == []


def test_open_uri_refuses_a_bookmark_that_launches(corpus, opened):
    with pytest.raises(document.DocumentError) as e:
        liens.open_uri({"bookmark": 8}, document.info()["revision"])
    assert e.value.code == "liens_not_uri" and opened == []


def test_address_is_one_argument(opened, tmp_path):
    doc = pymupdf.open()
    doc.new_page(width=200, height=200)
    x = doc.get_new_xref()
    doc.update_object(x, '<< /Type /Annot /Subtype /Link /Rect [0 0 100 100] '
                         '/A << /S /URI /URI (https://exemple.org/a b"c<d>e) >> >>')
    doc.xref_set_key(doc[0].xref, "Annots", f"[{x} 0 R]")
    document.open_bytes(doc.tobytes(), name="q.pdf")
    liens.open_uri({"page": 0, "link": 0}, document.info()["revision"])
    assert opened == ["https://exemple.org/a%20b%22c%3Cd%3Ee"]  # a control character is refused (B01)


def test_routes(corpus, opened, make_server):
    server = make_server()
    with httpx.Client(base_url=server.url, headers=server.headers()) as c:
        rev = document.info()["revision"]
        r = c.get(f"/api/liens/page/0?revision={rev}")
        assert r.status_code == 200 and len(r.json()["links"]) == len(e38_pdfs.LINKS)
        assert c.get("/api/liens/page/99").json()["error"] == "liens_no_such_page"
        assert c.get("/api/liens/page/x").json()["error"] == "liens_no_such_page"
        assert c.get("/api/liens/page/0?revision=abc").json()["error"] == "liens_bad_request"
        assert c.get(f"/api/liens/page/0?revision={rev + 5}").json()["error"] == "liens_stale"
        assert len(c.get("/api/liens/signets").json()["items"]) == len(e38_pdfs.BOOKMARKS)
        r = c.post("/api/liens/ouvrir", content=b"[1]")
        assert r.status_code == 422 and r.json()["error"] == "liens_bad_request"
        r = c.post("/api/liens/ouvrir", json={"page": 0, "link": 13, "revision": rev})
        assert r.status_code == 200, r.text
        # the page may not name the address: a field "uri" is not read
        r = c.post("/api/liens/ouvrir", json={"page": 0, "link": 0, "uri": "https://autre.example/", "revision": rev})
        assert r.json()["error"] == "liens_not_uri"
    with httpx.Client(base_url=server.url) as c:  # without the token
        assert c.post("/api/liens/ouvrir", json={"page": 0, "link": 13}).status_code == 403
    assert opened == ["https://exemple.org/page?x=1&y=2"]


def _samples() -> list[Path]:
    files = sorted(SAMPLES.glob("*.pdf")) if SAMPLES.is_dir() else []
    if not files:
        pytest.skip("echantillons/liens/ is empty")
    return files


def test_human_pdf_every_link_and_bookmark_leads_where_its_table_says():
    """Recipe point 9: the PDF of the human; each link and bookmark goes where PyMuPDF's own
    table of the PDF says (page and point, address)."""
    for path in _samples():
        document.open_path(str(path))
        with document.locked() as doc:
            pages = doc.page_count
            table = [[l for l in doc[i].get_links()] for i in range(pages)]
            toc = doc.get_toc(simple=False)
        total = 0
        for i in range(pages):
            ours = liens.page_links(i)["links"]
            assert len(ours) == len(table[i]), f"{path.name} page {i + 1}"
            for mine, theirs in zip(ours, table[i]):
                total += 1
                assert all(_close(a, b, 0.05) for a, b in zip(mine["rect"], theirs["from"])), (path.name, i, mine)
                if theirs["kind"] == pymupdf.LINK_URI:
                    assert mine["kind"] == "uri" and mine["uri"] == liens._safe_uri(theirs["uri"].strip())
                elif theirs["kind"] in (pymupdf.LINK_GOTO, pymupdf.LINK_NAMED) and theirs.get("page", -1) >= 0:
                    assert mine["kind"] == "page" and mine["page"] == theirs["page"], (path.name, i, mine)
        items = liens.outline()["items"]
        assert len(items) == len(toc)
        for item, entry in zip(items, toc):
            assert item["title"] == entry[1]
            if entry[2] >= 1:
                assert item["target"]["kind"] == "page" and item["target"]["page"] == entry[2] - 1
        assert total or items, f"{path.name} has neither link nor bookmark"
        document.close()

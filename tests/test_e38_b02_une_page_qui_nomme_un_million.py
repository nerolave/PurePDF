"""Step 38, B02: a page that names a million links holds the document for about 25 s.

Defect (security pass t1): ``GET /api/liens/page/{n}`` (``app.engine.liens.page_links``) read
every entry of the /Annots of the page, with no bound, under the document lock. A hostile PDF of
6 MB whose first page lists the same link annotation 1 000 000 times made one reading last about
25 s, every other call on the document (here the image of page 2) waiting as long, and the page
then received a million links to draw. MuPDF itself loads and renders that page in a fraction of
a second.

Category: work without bound under the lock of the document, on a hostile PDF. Expected: the
reading of the links of a page is bounded, by a written limit of the links read on a page
(``liens.MAX_LINKS``, sensible for a real PDF) and a parse that stops there instead of reading the
whole array; it holds the document about one second at most (bound below, with a wide margin for
a shared machine).
"""

from __future__ import annotations

import threading
import time

import pymupdf

from app.engine import document, liens

N = 1_000_000
# about one second beyond what MuPDF itself takes for the page (it loads the annotations of a
# page with it, 0.8 s for this one), doubled for a machine shared with other work
BUDGET_S = 2.0


def _hostile() -> bytes:
    doc = pymupdf.open()
    doc.new_page(width=200, height=200)
    doc.new_page(width=200, height=200)
    link = doc.get_new_xref()
    doc.update_object(link, "<< /Type /Annot /Subtype /Link /Rect [0 0 10 10] "
                            "/A << /S /URI /URI (https://exemple.org/) >> >>")
    arr = doc.get_new_xref()
    doc.update_object(arr, "[" + (f"{link} 0 R ") * N + "]")
    doc.xref_set_key(doc[0].xref, "Annots", f"{arr} 0 R")
    data = doc.tobytes()
    doc.close()
    return data


def test_a_million_links_on_a_page_do_not_hold_the_document():
    data = _hostile()
    document.open_bytes(data, name="millions.pdf")
    # precondition, read apart: the page names N link annotations, and MuPDF renders it quickly
    with document.locked() as doc:
        annots = doc.xref_get_key(doc[0].xref, "Annots")
        arr = int(annots[1].split()[0])
        assert doc.xref_object(arr, compressed=True).count(" R") == N
    t0 = time.perf_counter()
    document.render_png(0, 1.0)
    mupdf_s = time.perf_counter() - t0  # what MuPDF itself needs to load and draw that page
    assert mupdf_s < 2.0
    bound = mupdf_s + BUDGET_S

    took, got = {}, {}

    def read():
        t = time.perf_counter()
        try:
            got["links"] = liens.page_links(0)["links"]
        finally:
            took["links"] = time.perf_counter() - t

    worker = threading.Thread(target=read)
    worker.start()
    try:
        time.sleep(0.3)  # the reading has the lock
        t = time.perf_counter()
        document.render_png(1, 1.0)
        took["other"] = time.perf_counter() - t
    finally:
        worker.join()
    assert took["links"] < bound and took["other"] < bound, (
        f"reading the links of the page took {took['links']:.1f} s, and the image of another "
        f"page waited {took['other']:.1f} s for the document (bound {bound:.1f} s: MuPDF's own "
        f"{mupdf_s:.1f} s for the page, plus {BUDGET_S:.1f} s)")
    # the bound is a written limit: the first entries are read, no more
    limit = getattr(liens, "MAX_LINKS", None)
    assert isinstance(limit, int) and 1000 <= limit <= 20_000, f"no written limit of the links of a page: {limit!r}"
    links = got["links"]
    assert 0 < len(links) <= limit and all(l["kind"] == "uri" for l in links), len(links)


def _outline_pdf(n: int, pages: int = 1) -> bytes:
    """A PDF whose outline is a flat chain of ``n`` bookmarks, spread over ``pages`` pages."""
    doc = pymupdf.open()
    for _ in range(pages):
        doc.new_page(width=200, height=200)
    xs = [doc.get_new_xref() for _ in range(n)]
    root = doc.get_new_xref()
    for i, x in enumerate(xs):
        nxt = f"/Next {xs[i + 1]} 0 R " if i + 1 < n else ""
        doc.update_object(x, f"<< /Title (Signet {i}) /Parent {root} 0 R {nxt}"
                             f"/Dest [{doc[i % pages].xref} 0 R /Fit] >>")
    doc.update_object(root, f"<< /Type /Outlines /First {xs[0]} 0 R /Last {xs[-1]} 0 R /Count {n} >>")
    doc.xref_set_key(doc.pdf_catalog(), "Outlines", f"{root} 0 R")
    data = doc.tobytes()
    doc.close()
    return data


def test_an_outline_of_a_hundred_thousand_bookmarks_does_not_hold_the_document():
    """The same category on the bookmarks: ``doc.get_toc`` read every item, about 50 s for
    100 000 of them, under the lock of the document."""
    document.open_bytes(_outline_pdf(100_000), name="signets.pdf")
    t = time.perf_counter()
    items = liens.outline()["items"]
    took = time.perf_counter() - t
    assert took < BUDGET_S, f"reading the bookmarks took {took:.1f} s under the document lock"
    assert items and all(m["target"]["kind"] == "page" for m in items)
    assert [m["title"] for m in items[:3]] == ["Signet 0", "Signet 1", "Signet 2"]


def test_a_real_outline_is_read_whole():
    """The bound leaves a real outline whole: 2 000 bookmarks over 1 000 pages, all read, in the
    order and with the titles of ``doc.get_toc``."""
    document.open_bytes(_outline_pdf(2000, 1000), name="livre.pdf")
    items = liens.outline()["items"]
    with document.locked() as doc:
        toc = doc.get_toc(simple=False)
    assert [(m["level"], m["title"], m["target"]["page"] + 1) for m in items] == [tuple(e[:3]) for e in toc]


def test_a_real_page_of_links_is_read_whole():
    """The bound leaves a page of a real PDF whole: 600 links, each its own object, all read."""
    doc = pymupdf.open()
    page = doc.new_page(width=600, height=800)
    for k in range(600):
        x, y = 10 + (k % 20) * 29, 10 + (k // 20) * 25
        page.insert_link({"kind": pymupdf.LINK_URI, "from": pymupdf.Rect(x, y, x + 20, y + 20),
                          "uri": f"https://exemple.org/{k}"})
    document.open_bytes(doc.tobytes(), name="vrai.pdf")
    doc.close()
    links = liens.page_links(0)["links"]
    assert [l["uri"] for l in links] == [f"https://exemple.org/{k}" for k in range(600)]

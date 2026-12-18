"""Step 39, point 8 of the recipe: the badge of « Structure » from a count of its own.

``app.engine.compteurs.counts()`` (route ``GET /api/compteurs``) gives the number of pending
redaction zones, the badge of the task « Structure » on the rail, so that the badge stays right
at every revision while the panel is not shown and ``GET /api/structure`` is not asked. This
file proves, without the page:

* the count equals the one the panel drew it from before (the sum of ``rects`` of
  ``structure.describe()["redactions"]``) on documents with and without pending redactions,
  after a redaction added, applied and undone;
* the count reads neither the fonts, nor the objects, nor the bookmarks of the document: those
  readings are made to fail, ``structure.describe()`` then fails (the trap bites) and
  ``counts()`` still answers;
* the route answers the same count, and ``no_document`` when none is open.
"""

from __future__ import annotations

import httpx
import pymupdf
import pytest

from app.engine import compteurs, document, structure
from fixtures import e06_pdfs


def _structure_count() -> int:
    return sum(len(item["rects"]) for item in structure.describe()["redactions"])


def _many_redactions_pdf() -> bytes:
    """The file of step 06 with two more zones on page 3 and annotations that are no redaction."""
    doc = pymupdf.open(stream=e06_pdfs.redactions_pdf(), filetype="pdf")
    p3 = doc[2]
    p3.add_redact_annot(pymupdf.Rect(72, 200, 200, 220))
    p3.add_redact_annot(pymupdf.Rect(72, 240, 200, 260))
    p3.add_highlight_annot(pymupdf.Rect(72, 90, 200, 104))
    doc[0].add_text_annot((300, 300), "Note")
    out = doc.tobytes()
    doc.close()
    return out


CASES = {
    "full": e06_pdfs.full_pdf,
    "redactions": e06_pdfs.redactions_pdf,
    "many": _many_redactions_pdf,
    "bare": e06_pdfs.bare_pdf,
    "plain": e06_pdfs.plain_pdf,
}
EXPECTED = {"full": None, "redactions": 2, "many": 4, "bare": 0, "plain": 0}


@pytest.mark.parametrize("name", sorted(CASES))
def test_count_equals_the_one_of_structure(name):
    document.open_bytes(CASES[name](), name=f"{name}.pdf", discard=True)
    count = compteurs.counts()["redactions"]
    assert count == _structure_count()
    if EXPECTED[name] is not None:
        assert count == EXPECTED[name]


def test_count_follows_the_revisions():
    document.open_bytes(e06_pdfs.plain_pdf(), name="plain.pdf", discard=True)
    assert compteurs.counts()["redactions"] == _structure_count() == 0
    document.apply("e39-redact", lambda d: d[0].add_redact_annot(pymupdf.Rect(72, 72, 200, 100)))
    assert compteurs.counts()["redactions"] == _structure_count() == 1
    structure.apply_redactions(None, document.info()["revision"])
    assert compteurs.counts()["redactions"] == _structure_count() == 0
    document.undo()
    assert compteurs.counts()["redactions"] == _structure_count() == 1


def test_count_reads_no_font_object_nor_bookmark(monkeypatch):
    document.open_bytes(_many_redactions_pdf(), name="many.pdf", discard=True)

    def trap(*_args, **_kwargs):
        raise AssertionError("the count read the fonts, the objects or the bookmarks")

    for owner, names in ((pymupdf.Page, ("get_fonts", "get_images", "widgets")),
                         (pymupdf.Document, ("get_toc", "xref_length", "embfile_names",
                                             "xref_xml_metadata"))):
        for attr in names:
            monkeypatch.setattr(owner, attr, trap)
    for attr in ("_fonts", "_objects", "_bookmarks"):
        monkeypatch.setattr(structure, attr, trap)
    # the trap bites: the whole structure can no longer be read
    with pytest.raises(AssertionError):
        structure.describe()
    assert compteurs.counts() == {"redactions": 4}


def test_route(make_server):
    server = make_server()
    headers = server.headers()
    r = httpx.get(f"{server.url}/api/compteurs", headers=headers, timeout=30)
    assert r.status_code == 409 and r.json()["error"] == "no_document"
    document.open_bytes(_many_redactions_pdf(), name="many.pdf", discard=True)
    r = httpx.get(f"{server.url}/api/compteurs", headers=headers, timeout=30)
    assert r.status_code == 200 and r.json() == {"redactions": 4}
    r = httpx.get(f"{server.url}/api/compteurs", timeout=30)
    assert r.status_code in (401, 403)

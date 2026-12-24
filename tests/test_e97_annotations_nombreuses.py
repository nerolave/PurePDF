"""Step 97, point 3: the pane « Annoter » of a PDF of thousands of annotations opens quickly.

The speed is proved by what is read, not by a clock: the text of a page once and not under each
mark, the annotations of a page in a row and not each from the first, a revision once."""

from __future__ import annotations

import pymupdf
import pytest

from app.engine import annoter, document, javascript


def _marked(pages: int = 2, per: int = 60, rotation: int = 0) -> bytes:
    doc = pymupdf.open()
    for _ in range(pages):
        doc.new_page()
    for page in doc:
        for r in range(30):
            page.insert_text((50, 60 + r * 20), " ".join(f"mot{page.number}{r:02d}{k}" for k in range(8)), fontsize=9)
        words = page.get_text("words")
        for k in range(per):
            if k % 5 == 4:
                page.add_text_annot(words[k][:2], f"Remarque {k}")
            else:
                page.add_highlight_annot(pymupdf.Rect(words[k][:4]) | pymupdf.Rect(words[k + 1][:4]))
        page.set_rotation(rotation)
    return doc.tobytes()


@pytest.fixture
def reads(monkeypatch):
    """How many times the text of a page is read, and an annotation looked for from the first."""
    counts = {"text": 0, "load": 0}
    text, load = pymupdf.Page.get_text, pymupdf.Page.load_annot

    def get_text(self, option="text", **kw):
        counts["text"] += option == "rawdict"
        return text(self, option, **kw)

    def load_annot(self, ident):
        counts["load"] += 1
        return load(self, ident)

    monkeypatch.setattr(pymupdf.Page, "get_text", get_text)
    monkeypatch.setattr(pymupdf.Page, "load_annot", load_annot)
    return counts


def test_the_text_of_a_page_of_many_marks_is_read_once(reads):
    document.open_bytes(_marked(), "a.pdf")
    items = annoter.listing()["items"]
    assert len(items) == 120 and all(it["excerpt"] for it in items if it["boxes"])
    assert reads == {"text": 2, "load": 0}
    annoter.listing()
    assert reads == {"text": 2, "load": 0}


@pytest.mark.parametrize("rotation", [0, 90, 270])
def test_the_excerpts_are_those_read_under_each_mark(monkeypatch, rotation):
    data = _marked(rotation=rotation)
    document.open_bytes(data, "a.pdf")
    together = annoter.listing()["items"]
    monkeypatch.setattr(annoter, "MANY_MARKS", 10_000)
    document.open_bytes(data, "b.pdf", discard=True)
    assert annoter.listing()["items"] == together
    assert "mot0000 mot0001" in [it["excerpt"] for it in together]


def test_the_annotations_are_read_once_by_revision(monkeypatch):
    document.open_bytes(_marked(1, 20), "a.pdf")
    real, times = annoter._read_items, []
    monkeypatch.setattr(annoter, "_read_items", lambda doc: times.append(1) or real(doc))
    first = annoter.listing()
    first["items"][0]["text"] = "changed by the one who asked"
    second = annoter.listing()
    assert len(times) == 1 and second["items"][0]["text"] != "changed by the one who asked"
    annoter.remove([second["items"][0]["id"]], second["revision"])
    assert len(annoter.listing()["items"]) == 19
    document.undo()
    assert len(annoter.listing()["items"]) == 20
    document.open_bytes(_marked(1, 10), "b.pdf", discard=True)
    assert len(annoter.listing()["items"]) == 10


@pytest.mark.parametrize("body, stray", [
    ("<</A[[<</#4A#53(x)/S/URI>>]]>>", True), ("<</JS(x)>>", True), ("<</K<</L[<</JS 1 0 R>>]>>>>", True),
    ("<</S/JavaScript/JS(x)>>", False), ("<</Z(/JS)>>", False), ("<</JSX(x)>>", False)])
def test_a_hidden_script_is_still_found_wherever_it_lies(body, stray):
    doc = pymupdf.open()
    doc.new_page()
    xref = doc.get_new_xref()
    doc.update_object(xref, body)
    assert javascript._search_stray(doc) is stray

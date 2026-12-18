"""Step 20, B14 (B03 of step 19): each retouch of a text of the editor leaves an empty stream.

Defect: a retouch (edit or move) and a delete of a text of the editor take its call
`` q /fzFrmN Do Q `` out of the content stream that held it alone, and leave that stream in the
page as `` q  Q ``: a content stream that draws nothing (about 190 bytes in the file), one more
at every retouch.
Expected (recipe 20, point 14): after retouches, a delete, an undo and a redo, then
« Enregistrer », the file written holds no content stream that draws nothing; the page holds its
own streams and one call per text left, which render as before.
"""

from __future__ import annotations

import re

import pymupdf

from app.engine import document, textlayer
from fixtures import e03_pdfs

_EMPTY = re.compile(rb"(?<!\S)q\s+Q(?!\S)")


def _draws_nothing(data: bytes) -> bool:
    """Only balanced ``q Q`` pairs and blanks."""
    previous = None
    while previous != data:
        previous, data = data, _EMPTY.sub(b" ", data)
    return not data.strip()


def _body(**extra):
    return {"page": 0, "x": 120, "y": 200, "text": "Bonjour", "font": "helv", "size": 16,
            "color": "#1e3c8c", **extra}


def test_retouches_then_save_leave_no_empty_stream(tmp_path):
    source = e03_pdfs.pages_pdf()
    with pymupdf.open(stream=source, filetype="pdf") as d:
        own = len(d[0].get_contents())
    document.open_bytes(source, name="e20.pdf")
    first = textlayer.add(_body())["id"]
    second = textlayer.add(_body(y=300, text="Second"))["id"]
    first = textlayer.edit({"page": 0, "id": first, "text": "Bonsoir"})["id"]
    first = textlayer.edit({"page": 0, "id": first, "size": 20})["id"]
    first = textlayer.move({"page": 0, "id": first, "x": 150, "y": 220})["id"]
    textlayer.delete({"page": 0, "id": second})
    document.undo()
    document.redo()
    with document.locked() as doc:
        live = [(x, doc.xref_stream(x)) for x in doc[0].get_contents()]
    assert not [x for x, data in live if _draws_nothing(data)], live
    target = tmp_path / "out.pdf"
    document.save(str(target))
    with pymupdf.open(target) as d:
        streams = [d.xref_stream(x) for x in d[0].get_contents()]
        empty = [s for s in streams if _draws_nothing(s)]
        assert not empty, (len(streams), empty)
        assert len(streams) == own + 1, streams  # its own, and one call of the text left
        words = [w[4] for w in d[0].get_text("words")]
        assert "Bonsoir" in words and "Second" not in words and "Bonjour" not in words
    objs = [o for o in textlayer.list_objects(0)["objects"] if o["page"] == 0]
    assert [o["settings"]["text"] for o in objs] == ["Bonsoir"]
    assert (objs[0]["settings"]["x"], objs[0]["settings"]["size"]) == (150, 20)

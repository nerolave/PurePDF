"""A text of the editor on a page whose content is not wrapped (a web page printed by Chrome).

Before the fix, show_pdf_page added a stream "q" and a stream "Q" around the old content of
such a page, and _attach wrote the call of the text into every new stream: the text was drawn
three times, read as « called_twice », not editable, with no blue frame (the human's trial of
1.04, 2026-11-18).
"""

from __future__ import annotations

from app.engine import document, textlayer
from fixtures.pdf_non_enveloppe import unwrapped_pdf


def _open() -> None:
    document.close()
    document.open_bytes(unwrapped_pdf(2), name="chrome.pdf")


def _body(text="test 2", **extra):
    return {"page": 0, "x": 200, "y": 150, "text": text, "font": "helv", "size": 12, "color": "#000000", **extra}


def _calls(name: str) -> int:
    with document.locked() as doc:
        return sum(len([c for c in textlayer._do_calls(doc.xref_stream(x) or b"") if c[0] == name.encode()])
                   for x in doc[0].get_contents())


def _objects():
    with document.locked() as doc:
        return textlayer.objects(doc, 0)


def _words(text: str) -> int:
    with document.locked() as doc:
        return sum(1 for w in doc[0].get_text("words") if w[4] == text)


def test_a_text_on_an_unwrapped_page_is_drawn_once_and_stays_editable():
    _open()
    made = textlayer.add(_body("Bonjour"))
    objs = _objects()
    assert [o["editable"] for o in objs] == [True], objs
    assert objs[0]["id"] == made["id"]
    with document.locked() as doc:
        name = textlayer._page_objects(doc, 0)[0]["name"]
    assert _calls(name) == 1
    assert _words("Bonjour") == 1
    # the old content of the page is still drawn, inside its q ... Q
    assert _words("Texte") == 1
    with document.locked() as doc:
        assert doc[0].is_wrapped


def test_edit_move_and_a_second_text_on_an_unwrapped_page():
    _open()
    first = textlayer.add(_body("Bonjour"))
    textlayer.edit({"page": 0, "id": first["id"], "text": "Bonsoir"})
    edited = _objects()[0]
    textlayer.move({"page": 0, "id": edited["id"], "x": 260, "y": 300})
    textlayer.add(_body("Second", y=400))
    objs = _objects()
    assert sorted(o["settings"]["text"] for o in objs if o["editable"]) == ["Bonsoir", "Second"], objs
    assert all(o["editable"] for o in objs)
    assert _words("Bonsoir") == 1 and _words("Second") == 1 and _words("Bonjour") == 0

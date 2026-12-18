"""Defect B10 of step 45: a mark ``/EditeurPDFStyle`` placed after an inline image (``BI ... ID
<data> EI``) in a content stream was neither read nor removed.

Before the fix, ``textedit._tokens`` stops at the operator ``ID``, so ``richtext._style_marks`` saw
nothing after it. MuPDF puts the marks there itself: any redaction of the page (another
« Modifier la ligne », a « Caviarder » applied elsewhere) rewrites all its streams into one, the
inline image of origin first and the marks of step 45 after it. The struck and highlighted words
were then lost when the page was read again, and their fill and line left orphan under the text
written again without style.

Expected: the reader skips a whole inline image (from ``ID`` to an ``EI`` preceded by a white space
and followed by a white space or the end of the stream) and goes on reading by tokens; an inline
image without such an ``EI`` makes it leave the stream as it is (nothing read, nothing removed,
nothing raised). The stream rebuilt gives back the bytes of the inline image unchanged.

The same file keeps the check asked with it: the marks of a line survive a redaction applied
elsewhere on the page by ``structure.apply_redactions`` (the function of « Caviarder »), on a page
with or without an inline image.
"""

from __future__ import annotations

import re

import pymupdf
import pytest

from app.engine import document, richtext, structure

BASE = 200.0
SIZE = 14.0
TEXT = "Ligne avec une image"
STYLED = "avec"
YELLOW = (1.0, 1.0, 0.0)
# an inline image of 2 x 2 grey pixels drawn before the line of text
IMAGE = b"q 20 0 0 20 300 600 cm BI /W 2 /H 2 /CS /G /BPC 8 ID \x00\xff\xff\x00 EI Q\n"
INLINE = re.compile(rb"BI\b.*?\sID\s.*?\sEI(?=\s|$)", re.S)
MARK = (b"/EditeurPDFStyle <</K/fill/C(#ffff00)/R[72 188.8 150 202.8]>> BDC\n"
        b"q 1 1 0 rg 72 639.2 78 14 re f Q\nEMC\n")


def _pdf(head: bytes = IMAGE, tail: bytes = b"") -> bytes:
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    page.insert_text((72, BASE), TEXT, fontname="helv", fontsize=SIZE)
    xref = page.get_contents()[-1]
    doc.update_stream(xref, head + (doc.xref_stream(xref) or b"") + b"\n" + tail)
    data = doc.tobytes()
    doc.close()
    return data


def _streams() -> bytes:
    with document.locked() as doc:
        return b"".join(doc.xref_stream(x) or b"" for x in doc[0].get_contents())


def _line() -> dict:
    return next(ln for b in richtext.analyze(0)["blocks"] for ln in b["lines"] if ln["text"].startswith("Ligne"))


def _letters() -> list:
    """(letter, strike, highlight) of each letter of the line, as the page reads it."""
    return [(c, bool(s.get("strike")), s.get("highlight")) for s in _line()["spans"] for c in s["text"]]


def _expected(styled: bool) -> list:
    start = TEXT.index(STYLED)
    return [(c, styled and start <= i < start + len(STYLED), "#ffff00" if styled and start <= i < start + len(STYLED)
             else None) for i, c in enumerate(TEXT)]


def _edit(styled: bool) -> None:
    ln = _line()
    s = ln["spans"][0]
    p = {"font": s["font_id"], "size": s["size"], "bold": False, "italic": False, "underline": False,
         "color": s["color"]}
    start = TEXT.index(STYLED)
    style = {"strike": True, "highlight": "#ffff00"} if styled else {}
    passages = [{**p, "text": TEXT[:start]}, {**p, "text": STYLED, **style}, {**p, "text": TEXT[start + len(STYLED):]}]
    richtext.edit(0, [ln["rect"]], passages, revision=document.info()["revision"], mode="ligne")


def _reopen() -> None:
    with document.locked() as doc:
        data = doc.tobytes()
    document.close()
    document.open_bytes(data, name="b10.pdf")


def _drawn() -> list:
    """(kind, colour) of each drawing of the page that is a fill or line of step 45."""
    with document.locked() as doc:
        out = []
        for d in doc[0].get_drawings():
            fill = tuple(round(v, 2) for v in (d.get("fill") or ()))
            if d["type"] == "f" and fill == YELLOW:
                out.append(("fill", fill))
            if d["type"] == "s" and len(d["items"]) == 1 and d["items"][0][0] == "l":
                out.append(("line", tuple(d.get("color") or ())))
        return out


def _redact_elsewhere() -> None:
    with document.locked() as doc:
        doc[0].add_redact_annot(pymupdf.Rect(400, 100, 450, 120)).update()
    structure.apply_redactions(0, document.info()["revision"])


def _images() -> list:
    with document.locked() as doc:
        return [tuple(round(v, 1) for v in i["bbox"]) for i in doc[0].get_image_info()]


@pytest.mark.parametrize("image", [True, False], ids=["inline_image", "no_image"])
def test_a_line_struck_and_highlighted_keeps_its_styles_through_a_redaction_elsewhere(image):
    """« Modifier la ligne » with one word struck and highlighted, then « Caviarder » applied
    elsewhere on the page: the page read again, then reopened, gives the word its styles letter by
    letter; the line written again without style leaves no fill nor line, and the inline image of
    origin keeps its place and its bytes."""
    document.close()
    document.open_bytes(_pdf(IMAGE if image else b""), name="b10.pdf")
    images = _images()
    _edit(styled=True)
    assert _letters() == _expected(True), _letters()
    _redact_elsewhere()
    if image:
        # MuPDF wrote the marks after the inline image, in the same stream: the case of B10
        merged = _streams()
        assert merged.find(b"EditeurPDFStyle") > merged.find(b" EI"), merged
    assert _letters() == _expected(True), _letters()
    _reopen()
    assert _letters() == _expected(True), _letters()
    assert sorted(_drawn()) == [("fill", YELLOW), ("line", (0.0, 0.0, 0.0))], _drawn()
    inline = INLINE.findall(_streams())
    _edit(styled=False)
    assert _letters() == _expected(False), _letters()
    after = _streams()
    assert b"EditeurPDFStyle" not in after, after
    assert _drawn() == [], _drawn()
    assert INLINE.findall(after) == inline, (INLINE.findall(after), inline)
    assert _images() == images, (_images(), images)


def test_a_mark_before_an_inline_image_is_read_and_removed_and_the_image_kept_byte_for_byte():
    """The other order: the mark first, then an inline image whose data hold « EMC » and the name of
    the mark; the image is never read as a mark, and the stream rebuilt keeps it byte for byte."""
    tricky = b"q 20 0 0 20 300 600 cm BI /W 29 /H 1 /CS /G /BPC 8 ID EMC /EditeurPDFStyle BDC EI\xff\x00 EI Q\n"
    tail = MARK + tricky
    document.close()
    document.open_bytes(_pdf(b"", tail), name="b10.pdf")
    raw = _streams()
    assert tricky in raw, raw
    spans = _line()["spans"]
    assert any(s.get("highlight") == "#ffff00" for s in spans), spans
    with document.locked() as doc:
        page = doc[0]
        assert len(richtext._marks(page)) == 1, richtext._marks(page)
        line = next(ln for ln in richtext._analysis(page).lines if ln.text.startswith("Ligne"))
        richtext._erase_styles(page, [line])
    after = _streams()
    assert after == raw.replace(MARK.rstrip(), b""), after


@pytest.mark.parametrize("data", [b"\x00\xff EIx \x01", b"\x00\xff\x01"], ids=["ei_glued", "no_ei"])
def test_an_inline_image_without_its_end_leaves_the_stream_as_it_is(data):
    """An inline image whose ``EI`` cannot be found: the mark after it is neither read nor removed,
    nothing raises."""
    tail = b"q BI /W 1 /H 1 /CS /G /BPC 8 ID " + data + b"\n" + MARK
    document.close()
    document.open_bytes(_pdf(b"", tail), name="b10.pdf")
    raw = _streams()
    richtext.analyze(0)
    with document.locked() as doc:
        page = doc[0]
        assert richtext._marks(page) == []
        line = next(ln for ln in richtext._analysis(page).lines if ln.text.startswith("Ligne"))
        richtext._erase_styles(page, [line])
    assert _streams() == raw, _streams()

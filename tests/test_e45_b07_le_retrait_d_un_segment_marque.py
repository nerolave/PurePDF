"""Defect B07 of step 45: the removal of a marked segment cut up to the first « EMC » met, not up to
the operator EMC that closes the mark.

Before the fix, ``_MARKED`` (a regular expression ``/EditeurPDFStyle <<...>> BDC (.*?) EMC``) read the
content stream as text: a mark ``/EditeurPDFStyle`` without its own EMC, a mark holding another marked
content, or a string or a name holding « EMC » made « Modifier la ligne » cut drawings of origin out
of the page, or leave a BDC without its EMC. The PDF opened comes from outside: such a stream is
reachable.

Expected: the stream is read by PDF tokens; a mark ``EditeurPDFStyle`` is removed (and read back) only
when it is well formed, closed by its own EMC at its level of nesting, and holds only what step 45
writes (one fill or one line); any other form is left byte for byte and never read as a style; no
input raises.
"""

from __future__ import annotations

import pymupdf
import pytest

from app.engine import document, richtext

BASE = 200.0
SIZE = 14.0
TEXT = "Ligne avec une marque"
MARK = b"/EditeurPDFStyle <</K/fill/C(#ffff00)/R[72 188.8 150 202.8]>> BDC\n"
BLUE = b"q 0 0 1 rg 50 50 100 20 re f Q\n"
GREEN = b"q 0 1 0 rg 300 50 40 20 re f Q\n"
OURS = b"q 1 1 0 rg 72 639.2 78 14 re f Q\n"

# forms that are not a mark of the editor: each must stay byte for byte, never read as a style
FORGED = {
    "no_emc_then_marked_content": MARK + BLUE + b"/Span <</ActualText (z)>> BDC\n" + GREEN + b"EMC\n",
    "no_emc_then_string_with_emc": MARK + BLUE + b"/P <</T (xEMCx)>> BDC\n" + GREEN + b"EMC\n",
    "no_emc_then_name_with_emc": MARK + BLUE + b"/P <</EMCx 1>> BDC\n" + GREEN + b"EMC\n",
    "mark_holding_another_bdc": MARK + BLUE + b"/P <<>> BDC\n" + GREEN + b"EMC\nEMC\n",
    "mark_holding_two_fills": MARK + OURS + BLUE + b"EMC\n",
    "mark_holding_a_text": MARK + OURS + b"BT /F9 10 Tf 300 60 Td (x) Tj ET\nEMC\n",
    "mark_as_a_dict_value": b"/P <</X /EditeurPDFStyle <</K/fill/C(#ffff00)/R[72 188.8 150 202.8]>> >> BDC\n"
                            + OURS + b"EMC\n",
}

# broken inputs: nothing raises, nothing is cut
BROKEN = {
    "truncated_dict": b"/EditeurPDFStyle <</K/fill/C(#ffff00",
    "three_numbers": b"/EditeurPDFStyle <</K/fill/C(#ffff00)/R[1 2 3]>> BDC\n" + OURS + b"EMC\n",
    "words_in_rect": b"/EditeurPDFStyle <</K/fill/C(#ffff00)/R[a b c d]>> BDC\n" + OURS + b"EMC\n",
    "unterminated_string": b"/EditeurPDFStyle <</K/fill/C(#ffff00 BDC q Q EMC",
    "unbalanced_q": MARK + b"q 1 1 0 rg 72 639.2 78 14 re f\nEMC\n",
    "extra_key": b"/EditeurPDFStyle <</K/fill/C(#ffff00)/R[72 188.8 150 202.8]/Z 1>> BDC\n" + OURS + b"EMC\n",
}


def _pdf(tail: bytes) -> bytes:
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    page.insert_text((72, BASE), TEXT, fontname="helv", fontsize=SIZE)
    xref = page.get_contents()[-1]
    doc.update_stream(xref, (doc.xref_stream(xref) or b"") + b"\n" + tail)
    data = doc.tobytes()
    doc.close()
    return data


def _streams() -> bytes:
    with document.locked() as doc:
        return b"".join(doc.xref_stream(x) or b"" for x in doc[0].get_contents())


def _line(page):
    return next(ln for ln in richtext._analysis(page).lines if ln.text.startswith("Ligne"))


def _colours() -> set:
    with document.locked() as doc:
        return {tuple(round(v, 2) for v in (d.get("fill") or ())) for d in doc[0].get_drawings()}


@pytest.mark.parametrize("case", sorted(FORGED))
def test_a_form_not_written_by_the_step_is_left_whole_and_never_read(case):
    document.close()
    document.open_bytes(_pdf(FORGED[case]), name="b07.pdf")
    before = _streams()
    # never read as a style of the line
    spans = next(ln for b in richtext.analyze(0)["blocks"] for ln in b["lines"] if ln["text"].startswith("Ligne"))["spans"]
    assert all(not s.get("strike") and not s.get("highlight") for s in spans), (case, spans)
    # the removal before a rewrite cuts nothing of it
    with document.locked() as doc:
        page = doc[0]
        richtext._erase_styles(page, [_line(page)])
    assert _streams() == before, (case, _streams(), before)
    # the full « Modifier la ligne » keeps the drawings of origin that follow the mark
    colours = _colours()
    ln = next(ln for b in richtext.analyze(0)["blocks"] for ln in b["lines"] if ln["text"].startswith("Ligne"))
    s = ln["spans"][0]
    richtext.edit(0, [ln["rect"]], [{"text": "Ligne changée", "font": s["font_id"], "size": s["size"],
                                     "bold": False, "italic": False, "underline": False, "color": s["color"]}],
                  revision=document.info()["revision"], mode="ligne")
    for c in ((0.0, 0.0, 1.0), (0.0, 1.0, 0.0)):
        assert (c in colours) == (c in _colours()), (case, c, _colours())


def test_a_mark_of_the_step_inside_another_marked_content_goes_and_leaves_it_balanced():
    tail = b"/P <<>> BDC\n" + MARK + OURS + b"EMC\n" + BLUE + b"EMC\n"
    document.close()
    document.open_bytes(_pdf(tail), name="b07.pdf")
    spans = next(ln for b in richtext.analyze(0)["blocks"] for ln in b["lines"] if ln["text"].startswith("Ligne"))["spans"]
    assert [(s["text"], s.get("highlight")) for s in spans] == [("Ligne avec u", "#ffff00"), ("ne marque", None)], spans
    with document.locked() as doc:
        page = doc[0]
        richtext._erase_styles(page, [_line(page)])
    after = _streams()
    assert MARK not in after and OURS not in after, after
    assert b"/P <<>> BDC\n" in after and after.count(b"BDC") == after.count(b"EMC") == 1, after
    assert BLUE in after, after


@pytest.mark.parametrize("case", sorted(BROKEN))
def test_a_broken_stream_raises_nothing_and_is_not_cut(case):
    document.close()
    document.open_bytes(_pdf(BROKEN[case]), name="b07.pdf")
    before = _streams()
    richtext.analyze(0)
    with document.locked() as doc:
        page = doc[0]
        richtext._erase_styles(page, [_line(page)])
        richtext._marks(page)
    assert _streams() == before, (case, _streams(), before)

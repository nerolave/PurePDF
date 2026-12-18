"""Step 25, security pass of tour 7: the sweep by value of a redaction erases the /V of a
field that holds the value redacted, but keeps its appearance when the reader wrapped that
value over two lines.

Defect: ``sweep_values`` of ``app/engine/overlay.py`` looks for each line of the value
redacted inside one string of the appearance stream (``_drawn``). A multi-line text field
whose value is longer than its width is drawn by its writer (MuPDF here, Acrobat as well)
one string per wrapped line, so the whole value is in no single string. Redacting the field
« nom » (page 1) then erases the /V of « signataire » (page 2), which holds the same text,
yet leaves its appearance, which still draws the value redacted: the saved file keeps it
and page 2 shows it.

Expected (rule 3 of step 25 and rule (2) of tour 7): after the redaction, no /V and no
appearance of the saved file holds or draws the value redacted; page 2 no longer shows it.
"""

from __future__ import annotations

import pymupdf

from app.engine import document, structure

VALUE = "Jean-Pierre Dupont de la Fontaine-Marchand"
ZONE = pymupdf.Rect(40, 45, 310, 135)  # page 1, over the widget of « nom »


class PreconditionError(Exception):
    """The decor of the test is not the one it needs."""


def _form() -> bytes:
    doc = pymupdf.open()
    for name in ("nom", "signataire"):
        page = doc.new_page(width=595, height=842)
        widget = pymupdf.Widget()
        widget.field_type = pymupdf.PDF_WIDGET_TYPE_TEXT
        widget.field_name = name
        widget.field_flags = pymupdf.PDF_TX_FIELD_IS_MULTILINE
        widget.field_value = VALUE
        widget.text_fontsize = 12
        widget.rect = pymupdf.Rect(50, 50, 200, 120)
        page.add_widget(widget)
    data = doc.tobytes()
    doc.close()
    doc = pymupdf.open(stream=data)
    doc[0].add_redact_annot(ZONE)
    data = doc.tobytes()
    doc.close()
    return data


def _appearance(doc: pymupdf.Document, xref: int) -> bytes:
    kind, value = doc.xref_get_key(xref, "AP/N")
    return (doc.xref_stream(int(value.split()[0])) or b"") if kind == "xref" else b""


def test_the_sweep_removes_a_wrapped_appearance_of_the_value_redacted(tmp_path):
    document.open_bytes(_form(), name="formulaire.pdf", discard=True)
    with document.locked() as doc:
        other = [(w.xref, w.field_name, w.field_value) for w in doc[1].widgets()]
        stream = _appearance(doc, other[0][0]) if other else b""
        if [o[1:] for o in other] != [("signataire", VALUE)] or b"Dupont" not in stream \
                or VALUE.encode() in stream:
            raise PreconditionError(f"page 2 does not draw the value wrapped: {other} {stream!r}")
    structure.apply_redactions(0, document.info()["revision"])
    target = tmp_path / "caviarde.pdf"
    document.save(str(target))
    out = pymupdf.open(target)
    shown = [[(w.field_name, w.field_value) for w in page.widgets()] for page in out]
    drawn = [_appearance(out, w.xref) for w in out[1].widgets()]
    text = out[1].get_text()
    out.close()
    assert not any(b"Dupont" in s for s in drawn) and "Dupont" not in text, \
        f"page 2 still draws the value redacted: fields {shown}, appearance {drawn!r}, text {text!r}"

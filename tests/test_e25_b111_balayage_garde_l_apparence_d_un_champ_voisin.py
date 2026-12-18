"""Step 25, complement of tour 7 (B108 to B111): the sweep by value of a redaction removed
the appearance of a field whose own value only contains the value redacted.

Defect: ``sweep_values`` of ``app/engine/overlay.py`` removes the /AP of every widget whose
appearance stream draws the redacted value in a string. Redacting the field « nom »
(« Dupont », page 1) thus took the appearance of the field « autre » (« Dupont-Martin »,
page 2), whose value is not redacted and legitimately contains « Dupont »: page 2 shows
nothing until a reader regenerates it.

Expected (rule of the arbiter, complement of tour 7): a widget whose appearance draws the
value redacted loses its /AP only when its own value, read up its /Parent chain after the
erasure, does not contain that text; « Dupont-Martin » keeps its appearance and shows on
page 2, while the value « Dupont » of « nom » is gone.
"""

from __future__ import annotations

import pymupdf

from app.engine import document, structure

ZONE = pymupdf.Rect(40, 45, 310, 85)  # page 1, over the widget of « nom »


class PreconditionError(Exception):
    """The decor of the test is not the one it needs."""


def _form() -> bytes:
    doc = pymupdf.open()
    for name, value in (("nom", "Dupont"), ("autre", "Dupont-Martin")):
        page = doc.new_page(width=595, height=842)
        widget = pymupdf.Widget()
        widget.field_type = pymupdf.PDF_WIDGET_TYPE_TEXT
        widget.field_name = name
        widget.field_value = value
        widget.rect = pymupdf.Rect(50, 50, 300, 80)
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


def test_the_sweep_keeps_the_appearance_of_a_field_whose_value_contains_the_text(tmp_path):
    document.open_bytes(_form(), name="formulaire.pdf", discard=True)
    with document.locked() as doc:
        other = [(w.xref, w.field_name, w.field_value) for w in doc[1].widgets()]
        if [o[1:] for o in other] != [("autre", "Dupont-Martin")] or \
                b"Dupont-Martin" not in _appearance(doc, other[0][0]) or \
                "Dupont-Martin" not in doc[1].get_text():
            raise PreconditionError(f"page 2 does not draw « Dupont-Martin » in its appearance: {other}")
    structure.apply_redactions(0, document.info()["revision"])
    target = tmp_path / "caviarde.pdf"
    document.save(str(target))
    out = pymupdf.open(target)
    shown = [[(w.field_name, w.field_value) for w in page.widgets()] for page in out]
    drawn = [b"Dupont-Martin" in _appearance(out, w.xref) for w in out[1].widgets()]
    text = out[1].get_text()
    out.close()
    assert shown == [[], [("autre", "Dupont-Martin")]] and drawn == [True] and "Dupont-Martin" in text, \
        f"« autre » lost its appearance or its value: shown {shown}, drawn {drawn}, page 2 text {text!r}"

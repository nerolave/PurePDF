"""Step 25, security pass of tour 7 (second): the sweep by value of a redaction erases the
/V of a rich text field that holds the value redacted, but keeps its /RV, the rich text
value Acrobat writes next to /V, which holds the same text.

Defect: ``sweep_values`` of ``app/engine/overlay.py`` erases a /V, /DV or /RV only when its
whole string is one of the values redacted. A rich text field (flag RichText, bit 26 of
/Ff) written by Acrobat carries its value twice: /V (Dupont) and /RV, an XHTML body
(<body ...><p>Dupont</p></body>). Redacting the field « nom » (page 1, plain text, value
« Dupont ») erases the /V of « signataire » (page 2, rich text, same value) and drops its
appearance, as rule (2) of tour 7 requires for a field that holds the same value, but
leaves its /RV: the value redacted stays in the saved file, where a rich text reader
(Acrobat) reads it.

Expected (rule 3 of step 25 and rule (2) of tour 7: « the value stays nowhere »): after
the redaction and the save, no object of the file holds the value redacted.
"""

from __future__ import annotations

import pymupdf

from app.engine import document, structure

VALUE = "Dupont"
ZONE = pymupdf.Rect(40, 45, 310, 135)  # page 1, over the widget of « nom »
RICH = ('<?xml version="1.0"?><body xmlns="http://www.w3.org/1999/xhtml" '
        'xmlns:xfa="http://www.xfa.org/schema/xfa-data/1.0/" xfa:APIVersion="Acroform:2.7.0.0" '
        'xfa:spec="2.1.0"><p dir="ltr" style="margin-top:0pt;margin-bottom:0pt">'
        f'{VALUE}</p></body>')
RICH_FLAG = 1 << 25


class PreconditionError(Exception):
    """The decor of the test is not the one it needs."""


def _form() -> bytes:
    doc = pymupdf.open()
    for name in ("nom", "signataire"):
        page = doc.new_page(width=595, height=842)
        widget = pymupdf.Widget()
        widget.field_type = pymupdf.PDF_WIDGET_TYPE_TEXT
        widget.field_name = name
        widget.field_value = VALUE
        widget.text_fontsize = 12
        widget.rect = pymupdf.Rect(50, 50, 200, 120)
        page.add_widget(widget)
    rich = next(w.xref for w in doc[1].widgets())
    doc.xref_set_key(rich, "Ff", str(RICH_FLAG))
    doc.xref_set_key(rich, "RV", pymupdf.get_pdf_str(RICH))
    data = doc.tobytes()
    doc.close()
    doc = pymupdf.open(stream=data)
    doc[0].add_redact_annot(ZONE)
    data = doc.tobytes()
    doc.close()
    return data


def _holders(doc: pymupdf.Document) -> list[tuple[int, str]]:
    """Every object (dictionary or decompressed stream) that holds the value."""
    found = []
    for xref in range(1, doc.xref_length()):
        text = doc.xref_object(xref, compressed=False)
        if VALUE in text:
            found.append((xref, text))
        elif doc.xref_is_stream(xref) and VALUE.encode() in (doc.xref_stream(xref) or b""):
            found.append((xref, "stream"))
    return found


def test_the_sweep_removes_the_rich_text_value_of_a_field_that_held_the_value(tmp_path):
    document.open_bytes(_form(), name="formulaire.pdf", discard=True)
    with document.locked() as doc:
        other = [(w.xref, w.field_name, w.field_value) for w in doc[1].widgets()]
        rv = doc.xref_get_key(other[0][0], "RV") if other else ("null", "")
        if [o[1:] for o in other] != [("signataire", VALUE)] or rv[0] != "string" \
                or VALUE not in rv[1]:
            raise PreconditionError(f"page 2 is not a rich text field of the value: {other} {rv}")
    structure.apply_redactions(0, document.info()["revision"])
    target = tmp_path / "caviarde.pdf"
    document.save(str(target))
    out = pymupdf.open(target)
    shown = [[(w.field_name, w.field_value) for w in page.widgets()] for page in out]
    holders = _holders(out)
    out.close()
    assert not holders, f"the saved file still holds « {VALUE} »: fields {shown}, objects {holders}"

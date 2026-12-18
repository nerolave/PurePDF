"""Step 25, security pass of tour 7: the sweep by value of a redaction erases the /V of a
comb field that holds the value redacted, but keeps its appearance, drawn one letter per
cell.

Defect: ``sweep_values`` of ``app/engine/overlay.py`` looks for the value redacted inside
one string of the appearance stream (``_drawn``). A comb text field (flag Comb, /MaxLen)
is drawn by its writer one letter per string (MuPDF writes ``[(D) -749 (u) ...] TJ``,
Acrobat one ``Tj`` per cell), so the value is in no single string. Redacting the field
« nom » (page 1) then erases the /V of « copie » (page 2), which holds the same text, yet
leaves its appearance: page 2 of the saved file still shows « D u p o n t ».

Expected (rule 3 of step 25 and rule (2) of tour 7): after the redaction, no appearance of
the saved file draws the value redacted; page 2 no longer shows its letters.
"""

from __future__ import annotations

import pymupdf

from app.engine import document, structure

ZONE = pymupdf.Rect(40, 45, 310, 85)  # page 1, over the widget of « nom »


class PreconditionError(Exception):
    """The decor of the test is not the one it needs."""


def _form() -> bytes:
    doc = pymupdf.open()
    for name in ("nom", "copie"):
        page = doc.new_page(width=595, height=842)
        widget = pymupdf.Widget()
        widget.field_type = pymupdf.PDF_WIDGET_TYPE_TEXT
        widget.field_name = name
        widget.field_flags = pymupdf.PDF_TX_FIELD_IS_COMB
        widget.text_maxlen = 6
        widget.field_value = "Dupont"
        widget.rect = pymupdf.Rect(50, 50, 300, 80)
        page.add_widget(widget)
    data = doc.tobytes()
    doc.close()
    doc = pymupdf.open(stream=data)
    doc[0].add_redact_annot(ZONE)
    data = doc.tobytes()
    doc.close()
    return data


def _letters(page: pymupdf.Page) -> str:
    return "".join(page.get_text().split())


def test_the_sweep_removes_the_comb_appearance_of_the_value_redacted(tmp_path):
    document.open_bytes(_form(), name="formulaire.pdf", discard=True)
    with document.locked() as doc:
        other = [(w.field_name, w.field_value) for w in doc[1].widgets()]
        if other != [("copie", "Dupont")] or _letters(doc[1]) != "Dupont":
            raise PreconditionError(f"page 2 does not show the comb field: {other} {doc[1].get_text()!r}")
    structure.apply_redactions(0, document.info()["revision"])
    target = tmp_path / "caviarde.pdf"
    document.save(str(target))
    out = pymupdf.open(target)
    shown = [[(w.field_name, w.field_value) for w in page.widgets()] for page in out]
    letters = _letters(out[1])
    out.close()
    assert "Dupont" not in letters, f"page 2 still shows the value redacted: fields {shown}, letters {letters!r}"

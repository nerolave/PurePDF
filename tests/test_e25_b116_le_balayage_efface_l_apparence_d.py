"""Step 25, B116 (review of tour 7, regression): the sweep by value of a redaction removes the
appearance of a widget that has nothing to do with the field redacted.

Defect: ``sweep_values`` of ``app/engine/overlay.py`` removes the /AP of every widget whose
appearance stream draws the redacted value in a string (``_drawn``), when that widget read no
erased value. Redacting the text field « t » of value « 3 » thus takes the appearance of a
ticked check box « c » of the same page, whose /AP /N /Yes draws « (3) Tj » in ZapfDingbats
(the form PyMuPDF writes): the box stays /AS /Yes but draws nothing. So for a push button
whose caption « Oui » is the value redacted.

Expected: a redaction takes only what the redacted value reaches; the box keeps its /AP and
stays ticked, the push button keeps its /AP.
"""

from __future__ import annotations

import pymupdf
import pytest

from app.engine import document, structure

ZONE = pymupdf.Rect(40, 40, 210, 80)  # over the text field « t » only


class PreconditionError(Exception):
    """The decor of the test is not the one it needs."""


def _form(value: str, kind: int) -> bytes:
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    text = pymupdf.Widget()
    text.field_type = pymupdf.PDF_WIDGET_TYPE_TEXT
    text.field_name = "t"
    text.field_value = value
    text.rect = pymupdf.Rect(50, 50, 200, 70)
    page.add_widget(text)
    other = pymupdf.Widget()
    other.field_type = kind
    other.field_name = "c"
    if kind == pymupdf.PDF_WIDGET_TYPE_CHECKBOX:
        other.field_value = True
        other.rect = pymupdf.Rect(50, 300, 70, 320)
    else:
        other.button_caption = value
        other.rect = pymupdf.Rect(50, 300, 200, 330)
    page.add_widget(other)
    data = doc.tobytes()
    doc.close()
    doc = pymupdf.open(stream=data)
    doc[0].add_redact_annot(ZONE)
    data = doc.tobytes()
    doc.close()
    return data


def _state(doc: pymupdf.Document) -> list:
    return [(w.field_name, doc.xref_get_key(w.xref, "AP")[0] != "null", doc.xref_get_key(w.xref, "AS")[1])
            for w in doc[0].widgets() if w.field_name == "c"]


@pytest.mark.parametrize("value, kind, state", [
    ("3", pymupdf.PDF_WIDGET_TYPE_CHECKBOX, "/Yes"),
    ("Oui", pymupdf.PDF_WIDGET_TYPE_BUTTON, "null"),
], ids=["check_box_drawing_3", "push_button_captioned_oui"])
def test_the_sweep_keeps_the_appearance_of_an_unrelated_widget(tmp_path, value, kind, state):
    document.open_bytes(_form(value, kind), name="formulaire.pdf", discard=True)
    with document.locked() as doc:
        before = _state(doc)
        if before != [("c", True, state)]:
            raise PreconditionError(f"the widget « c » has no appearance or not the state {state}: {before}")
    structure.apply_redactions(0, document.info()["revision"])
    target = tmp_path / "caviarde.pdf"
    document.save(str(target))
    out = pymupdf.open(target)
    after = _state(out)
    names = [w.field_name for w in out[0].widgets()]
    out.close()
    assert after == [("c", True, state)] and names == ["c"], \
        f"the widget « c » lost its appearance: {after}, widgets left {names}"

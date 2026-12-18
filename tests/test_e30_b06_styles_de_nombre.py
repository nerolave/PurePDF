"""Step 30, B06: a number is read and written in the style its field declares (recette 30, point 10).

``AFNumber_Format(decimals, style, ...)`` declares the marks of a number: style 0
``1,234.50``, 1 ``1234.50``, 2 ``1.234,50`` (shown by the Editor ``1 234,50``, decision
of the arbiter), 3 ``1234,50``, 4 ``1'234.50``. In « Remplir » a value typed in the
form the field shows is read in that form, a mark the field shows between thousands is
never taken for the decimal mark, and the value is written in the form of the style
(the point of style 2, never shown, is read by tests/test_e30_b13_un_point_tape_dans_un_champ.py).
The style of a field received stays as it is until « Format » is changed in
« Préparer ». A precondition raises RuntimeError, never AssertionError.
"""

from __future__ import annotations

import pymupdf
import pytest

from app.engine import document, overlay
from app.engine.document import DocumentError
from test_e29_formprep import Api, _open, _widget

NBSP = " "


@pytest.fixture
def api(make_server):
    return Api(make_server())


def _fmt(style: int, decimals: int = 2) -> dict:
    return {"type": "number", "decimals": decimals, "style": style, "currency": "", "prepend": True}


@pytest.mark.parametrize("style, typed, written", [
    # style 0, 1,234.50: the comma splits thousands, the point is decimal
    (0, "1234", "1,234.00"), (0, "1,500", "1,500.00"), (0, "1,234.75", "1,234.75"),
    (0, "1234.5", "1,234.50"), (0, "1 234 567.1", "1,234,567.10"), (0, "-1,000", "-1,000.00"),
    # style 1, 1234.50: no thousands mark, a comma read as the decimal mark
    (1, "1234.5", "1234.50"), (1, "1234,5", "1234.50"), (1, "1 234.5", "1234.50"), (1, "1,500", "1.50"),
    # style 2, 1.234,50 declared, shown 1 234,50: a space splits thousands, the point
    # only with a comma or in several groups (B13, tests/test_e30_b13_un_point_tape_dans_un_champ.py)
    (2, "1234,5", "1 234,50"), (2, "1.234,5", "1 234,50"), (2, "1.500,5", "1 500,50"),
    (2, "1" + NBSP + "234,567", "1 234,57"), (2, "-12", "-12,00"),
    # style 3, 1234,50: no thousands mark, a point read as the decimal mark
    (3, "1234,5", "1234,50"), (3, "1234.5", "1234,50"), (3, "1 234,5", "1234,50"),
    # style 4, 1'234.50: the apostrophe splits thousands, the point is decimal
    (4, "1'234.5", "1'234.50"), (4, "1234,5", "1'234.50"), (4, "1'500", "1'500.00"),
])
def test_each_style_reads_its_own_form_and_writes_it(style, typed, written):
    assert overlay.apply_format(typed, _fmt(style)) == written


@pytest.mark.parametrize("style, typed", [
    (0, "1,5"), (0, "1234,5"), (0, "1,50"), (0, "1,234,5"), (0, "1.234,5"),
    (1, "1,234.5"), (1, "1.2.3"),
    (2, "1,234.5"), (2, "1.234.567.5"), (2, "1.234,5.6"),
    (3, "1,234.5"), (3, "1,2,3"),
    (4, "1'5"), (4, "1,234.5"),
])
def test_a_mark_the_style_splits_thousands_by_is_never_the_decimal_mark(style, typed):
    with pytest.raises(DocumentError) as refused:
        overlay.apply_format(typed, _fmt(style))
    assert refused.value.code == "field_format"


@pytest.mark.parametrize("style, example, point", [
    (0, "1,234.50", "."), (1, "1234.50", "."), (2, "1 234,50", ","), (3, "1234,50", ","), (4, "1'234.50", "."),
])
def test_a_refusal_shows_the_form_of_the_style(style, example, point):
    with pytest.raises(DocumentError) as refused:
        overlay.apply_format("12a", _fmt(style))
    data = refused.value.extra
    assert (data["example"], data["point"], data["decimals"]) == (example, point, 2)


def _styled_pdf() -> bytes:
    """Five text fields ``s0`` to ``s4``, each of the number style of its name, as another software writes them."""
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    for style in range(5):
        widget = pymupdf.Widget()
        widget.field_type = pymupdf.PDF_WIDGET_TYPE_TEXT
        widget.field_name = f"s{style}"
        widget.rect = pymupdf.Rect(100, 100 + 40 * style, 300, 122 + 40 * style)
        widget.script_format = f'AFNumber_Format(2, {style}, 0, 0, "", true);'
        widget.script_stroke = f'AFNumber_Keystroke(2, {style}, 0, 0, "", true);'
        page.add_widget(widget)
    return doc.tobytes()


@pytest.mark.parametrize("style, typed, written", [
    (0, "1,500", "1,500.00"), (1, "1500,5", "1500.50"), (2, "1.500,5", "1 500,50"),
    (3, "1500.5", "1500,50"), (4, "1'500", "1'500.00"),
])
def test_remplir_reads_the_style_of_a_field_received_and_keeps_it(api, tmp_path, style, typed, written):
    _open(_styled_pdf())
    name = f"s{style}"
    field = next(x for x in api.overlay_fields() if x["name"] == name)
    if field.get("format", {}).get("type") != "number":
        raise RuntimeError(f"precondition: {name} carries a number format, read {field}")
    status, reply = api.fill(field, typed)
    assert status == 200, reply
    assert next(x for x in api.overlay_fields() if x["name"] == name)["value"] == written
    # « Préparer » changes another property: the style of the field stays the one received
    prep = api.field(name)
    api.ok("props", page=0, xref=prep["xref"], props={"tooltip": "Montant", "format": prep["props"]["format"]})
    target = tmp_path / "rouvert.pdf"
    document.save(str(target))
    document.open_path(str(target), discard=True)
    doc = pymupdf.open(target)
    w = _widget(doc, name)
    assert w.field_value == written
    # the actions live on the field dictionary, above the widget, where PyMuPDF wrote them
    obj = pymupdf.mupdf.pdf_load_object(pymupdf._as_pdf_document(doc), w.xref)
    assert (overlay.field_script(obj, "F"), overlay.field_script(obj, "K")) == \
        (f'AFNumber_Format(2, {style}, 0, 0, "", true);', f'AFNumber_Keystroke(2, {style}, 0, 0, "", true);')
    # a refusal keeps the value
    field = next(x for x in api.overlay_fields() if x["name"] == name)
    status, reply = api.fill(field, "12a")
    assert (status, reply["error"]) == (400, "field_format")
    assert next(x for x in api.overlay_fields() if x["name"] == name)["value"] == written

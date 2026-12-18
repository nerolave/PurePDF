"""Step 30, B13: a point typed in a field of number style 2 is the decimal mark when alone.

Style 2 of ``AFNumber_Format`` declares ``1.234,50``; the Editor shows it ``1 234,50`` and
never shows a point. Decision of the arbiter (round 3): in a field of style 2, a point
alone is read as the decimal comma (``12.5`` is 12,50, ``0.125`` is 0,13, ``1.250`` is
1,25, the decimal key of a French numeric keypad types a point); it splits thousands only
with a decimal comma in the same value (``1.234,56``) or in several groups
(``1.234.567``). Style 3 (``1234,50``) never splits thousands and reads the point the
same way. Styles 0, 1 and 4 keep the reading of round 2 (tests/test_e30_b06_styles_de_nombre.py).
A precondition raises RuntimeError, never AssertionError.
"""

from __future__ import annotations

import pymupdf
import pytest

from app.engine import document, overlay
from app.engine.document import DocumentError
from test_e29_formprep import Api, _open, _widget
from test_e30_b06_styles_de_nombre import _fmt, _styled_pdf


@pytest.fixture
def api(make_server):
    return Api(make_server())


READ = [
    ("0.125", "0,13", "0,13"), ("1.250", "1,25", "1,25"), ("12.5", "12,50", "12,50"),
    ("1234.56", "1 234,56", "1234,56"), ("1.5", "1,50", "1,50"), ("-0.5", "-0,50", "-0,50"),
    ("1.234,56", "1 234,56", None), ("1.234.567", "1 234 567,00", None),
    ("1.234.567,8", "1 234 567,80", None), ("1 234.5", "1 234,50", "1234,50"),
]


@pytest.mark.parametrize("typed, style2, style3", READ)
def test_a_point_alone_is_the_decimal_comma(typed, style2, style3):
    assert overlay.apply_format(typed, _fmt(2)) == style2
    if style3 is None:
        with pytest.raises(DocumentError):
            overlay.apply_format(typed, _fmt(3))
    else:
        assert overlay.apply_format(typed, _fmt(3)) == style3


@pytest.mark.parametrize("typed", ["1.234.567.5", "1.234,5.6", "1,234.5", "1.2.3", "1.23.456"])
def test_a_point_that_cannot_be_read_one_way_is_refused(typed):
    with pytest.raises(DocumentError) as refused:
        overlay.apply_format(typed, _fmt(2))
    assert (refused.value.code, refused.value.extra["example"]) == ("field_format", "1 234,50")


@pytest.mark.parametrize("typed, written", [("0.125", "0,13"), ("1.250", "1,25"), ("1.234,5", "1 234,50")])
def test_remplir_writes_the_point_read_as_a_comma_in_the_file(api, tmp_path, typed, written):
    _open(_styled_pdf())
    field = next(x for x in api.overlay_fields() if x["name"] == "s2")
    if field.get("format", {}).get("type") != "number":
        raise RuntimeError(f"precondition: s2 carries a number format, read {field}")
    status, reply = api.fill(field, typed)
    assert status == 200, reply
    assert next(x for x in api.overlay_fields() if x["name"] == "s2")["value"] == written
    target = tmp_path / "rouvert.pdf"
    document.save(str(target))
    assert _widget(pymupdf.open(target), "s2").field_value == written

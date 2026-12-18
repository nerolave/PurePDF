"""Step 30, B01: the standard formats the Editor applies itself are not told as JavaScript.

Recette 30, preamble and point 10: ``AFNumber_Format``, ``AFNumber_Keystroke``,
``AFDate_FormatEx``, ``AFDate_KeystrokeEx``, ``AFSpecial_Format(0)`` and
``AFSpecial_Keystroke(0)``, each alone in its action, are no JavaScript left unrun:
``javascript`` of ``GET /api/overlay/fields`` stays false for a file whose only
scripts they are, written by the Editor (« Préparer ») or by another software,
before and after a save and a reopening. Any other script keeps the notice, as on
main, and so does a script that mixes a standard format with anything else.
A precondition raises RuntimeError, never AssertionError.
"""

from __future__ import annotations

import pymupdf
import pytest

from app.engine import document, overlay
from fixtures import e08_formulaires_pdfs as f8
from fixtures import e29_pdfs as f29
from fixtures import e30_pdfs as f30
from test_e29_formprep import Api, _open

FORMATS = [{"type": "number", "decimals": d} for d in range(5)] + [{"type": "date"}, {"type": "zip"}]


@pytest.fixture
def api(make_server):
    return Api(make_server())


def _javascript(api) -> bool:
    status, reply = api.call("/api/overlay/fields")
    if status != 200:
        raise RuntimeError(f"GET /api/overlay/fields: {status} {reply}")
    return reply["javascript"]


def _reopen(tmp_path, name: str = "rouvert.pdf") -> None:
    target = tmp_path / name
    document.save(str(target))
    document.open_path(str(target), discard=True)


def _one_field(fmt: str | None, stroke: str | None, *, calc: str | None = None) -> bytes:
    """One page, one text field carrying ``fmt`` and ``stroke`` as another software writes them."""
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    widget = pymupdf.Widget()
    widget.field_type = pymupdf.PDF_WIDGET_TYPE_TEXT
    widget.field_name = "montant"
    widget.rect = pymupdf.Rect(100, 100, 300, 122)
    widget.script_format = fmt
    widget.script_stroke = stroke
    if calc:
        widget.script_calc = calc
    page.add_widget(widget)
    return doc.tobytes()


def _has(data: bytes) -> bool:
    doc = pymupdf.open(stream=data)
    try:
        return overlay.has_javascript(doc)
    finally:
        doc.close()


def test_a_date_field_created_is_no_javascript_before_and_after_reopening(api, tmp_path):
    _open(f29.no_field_pdf())
    if _javascript(api):
        raise RuntimeError("precondition: the PDF without field tells no JavaScript")
    api.ok("create", page=0, kind="date", rect=[72, 100, 162, 122])
    assert _javascript(api) is False
    _reopen(tmp_path)
    assert _javascript(api) is False
    doc = pymupdf.open(tmp_path / "rouvert.pdf")
    if "AFDate_FormatEx" not in "".join(doc.xref_object(x) for x in range(1, doc.xref_length())):
        raise RuntimeError("precondition: the date field carries its format action")


@pytest.mark.parametrize("fmt", FORMATS, ids=lambda f: f["type"] + str(f.get("decimals", "")))
def test_each_format_written_by_the_editor_is_no_javascript(api, tmp_path, fmt):
    _open(f29.no_field_pdf())
    field = api.ok("create", page=0, kind="text", rect=[72, 100, 222, 122])["field"]
    api.ok("props", page=0, xref=field["xref"], props={"format": fmt})
    assert _javascript(api) is False
    _reopen(tmp_path)
    assert _javascript(api) is False
    assert api.field("Texte1")["props"]["format"] == fmt


@pytest.mark.parametrize("fmt, stroke", [
    ('AFNumber_Format(2, 0, 0, 0, "", true);', 'AFNumber_Keystroke(2, 0, 0, 0, "", true);'),
    ('AFNumber_Format(0, 1, 0, 0, "€", false);', 'AFNumber_Keystroke(0, 1, 0, 0, "€", false);'),
    ('AFNumber_Format(3, 4, 0, 0, "", true)', 'AFNumber_Keystroke(3, 4, 0, 0, "", true)'),
    ('AFDate_FormatEx("mm/dd/yyyy");', 'AFDate_KeystrokeEx("mm/dd/yyyy");'),
    ("AFSpecial_Format(0);", "AFSpecial_Keystroke(0);"),
    ("AFSpecial_Format(0);", None),
])
def test_standard_formats_of_another_software_are_no_javascript(fmt, stroke):
    assert _has(_one_field(fmt, stroke)) is False


def test_a_standard_format_written_inside_the_widget_is_no_javascript():
    doc = pymupdf.open(stream=_one_field(None, None))
    xref = next(doc[0].widgets()).xref
    doc.xref_set_key(xref, "AA", "<</F<</S/JavaScript/JS(AFSpecial_Format\\(0\\);)>>"
                                 "/K<</S/JavaScript/JS(AFSpecial_Keystroke\\(0\\);)>>>>")
    assert _has(doc.tobytes()) is False


@pytest.mark.parametrize("fmt, stroke, calc", [
    # a format mixed with anything else in the same action
    ('AFNumber_Format(2, 0, 0, 0, "", true); app.alert("x");', None, None),
    ('app.beep(0); AFSpecial_Format(0);', None, None),
    ("AFSpecial_Format(0);", 'AFSpecial_Keystroke(0); event.rc = false;', None),
    # a call the Editor does not apply
    ('AFPercent_Format(2, 0);', None, None),
    ('AFSpecial_Format(2);', None, None),
    ('AFDate_FormatEx("hh:MM");', None, None),
    # a standard format next to a calculation
    ("AFSpecial_Format(0);", "AFSpecial_Keystroke(0);", 'event.value = 1;'),
])
def test_any_other_script_keeps_the_notice(fmt, stroke, calc):
    assert _has(_one_field(fmt, stroke, calc=calc)) is True


def test_a_standard_action_chained_to_another_keeps_the_notice():
    doc = pymupdf.open(stream=_one_field(None, None))
    xref = next(doc[0].widgets()).xref
    doc.xref_set_key(xref, "AA", "<</F<</S/JavaScript/JS(AFSpecial_Format\\(0\\);)"
                                 "/Next<</S/JavaScript/JS(app.beep\\(0\\);)>>>>>>")
    assert _has(doc.tobytes()) is True


@pytest.mark.parametrize("build", ["javascript_pdf", "javascript_calc_pdf", "javascript_page_pdf",
                                   "javascript_names_pdf"])
def test_the_scripts_of_step_08_keep_the_notice(build):
    assert _has(getattr(f8, build)()) is True


def test_a_pdf_with_formats_and_another_script_keeps_the_notice(api):
    _open(f30.format_fields())  # majuscules carries a script of its own
    assert _javascript(api) is True

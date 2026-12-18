"""Step 08, points 21 to 23 and 25, engine and routes of the form filled on the page (lot D1).

The engine gives each field what the page needs (kind, rectangle in points of the
unrotated page, read only, MaxLen, multiline, export value of a box and of the
buttons of a radio group, options of a list, editable and multiple choice flags,
order of tabulation); ``set_field`` writes every kind through ``document.apply``:
the box takes its own export value, the multiple choice list several values, a
text longer than MaxLen is refused (choice of lot D1: refused, never cut), the
appearance is regenerated. Every new input is refused in a coded error, never a
500, for each kind of bad input (string, huge integer, non finite float, list,
object, missing), without any change to the document.

Lot D2 (point 22, end): signature fields and push buttons listed apart with
their rectangle and caption; the JavaScript of a file found wherever it lives
(OpenAction, name tree, page, field actions), never run (a format and a
calculation leave the values as typed); ``open_id`` kept by a write and an
undo, new at each opening, so the page tells the JavaScript once per opening.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request

import pymupdf
import pytest

from app.engine import document, overlay
from app.engine.document import DocumentError
from fixtures import e08_formulaires_pdfs as f


def _open(data, name="formulaire.pdf"):
    document.open_bytes(data, name=name)


def _fields():
    with document.locked() as doc:
        return overlay.list_fields(doc)["fields"]


def _by_name():
    out = {}
    for field in _fields():
        key = field["name"] + ("/" + field["on_state"] if field["kind"] == "radio" else "")
        out[key] = field
    return out


def _set(field, value):
    with document.locked() as doc:
        args = overlay.check_field(doc, field["page"], field["xref"], value)
        document.apply("set_field", lambda d: overlay.set_field(d, **args), label="Remplissage d'un champ")


def _saved(tmp_path):
    target = tmp_path / "rempli.pdf"
    document.save(str(target))
    return pymupdf.open(target)


def _widget(doc, name, on_state=None):
    for page in doc:
        for w in page.widgets():
            if w.field_name == name and (on_state is None or overlay._decode_name(w.on_state()) == on_state):
                return w
    raise AssertionError(name)


# ---- what the page is told ------------------------------------------------------------

def test_each_kind_is_described_with_its_rectangle_flags_and_choices():
    _open(f.kinds_pdf())
    by = _by_name()
    assert by["nom"]["kind"] == "text" and by["nom"]["rect"] == [50, 60, 300, 80]
    assert by["nom"]["multiline"] is False and by["nom"]["maxlen"] == 0
    assert by["remarque"]["multiline"] is True and by["remarque"]["maxlen"] == 40
    assert by["accord"]["on_state"] == "Oui" and by["optin"]["on_state"] == "On"
    assert [by["Nature/" + n]["on_state"] for n in f.NATURE] == list(f.NATURE)
    assert by["ville"]["editable"] is False and by["ville"]["multiselect"] is False
    assert by["ville_libre"]["editable"] is True
    assert by["couleurs"]["multiselect"] is True and by["couleurs"]["values"] == []
    assert [o["value"] for o in by["couleurs"]["options"]] == list(f.COLOURS)
    assert by["fixe"]["readonly"] is True and by["nom"]["readonly"] is False
    # the order of tabulation follows the order of the annotations here
    assert [x["tab"] for x in _fields()] == list(range(11))


def test_tab_order_of_a_page_marked_by_rows():
    _open(f.table_pdf())
    ordered = sorted(_fields(), key=lambda x: x["tab"])
    assert [x["name"] for x in ordered] == list(f.TABLE_NAMES)
    # the annotations were added column by column: the order is not the order of the list
    assert [x["name"] for x in _fields()] != list(f.TABLE_NAMES)


def test_rectangle_of_a_rotated_page_is_in_points_of_the_unrotated_page():
    _open(f.rotated_pdf())
    by = _by_name()
    assert by["texte1"]["rect"] == by["texte2"]["rect"] == [60, 100, 300, 124]
    with document.locked() as doc:
        assert doc[1].rotation == 90


def test_signature_field_and_push_button_are_kept_for_lot_d2():
    for data, kind in ((f.signature_pdf(), "signature"), (f.button_pdf(), "button")):
        _open(data)
        with document.locked() as doc:
            others = overlay.other_widgets(doc)
        assert [o["kind"] for o in others] == [kind]
        assert [x["name"] for x in _fields()] == ["nom"]


# ---- writing every kind ------------------------------------------------------------------

def test_every_kind_written_then_read_back_after_save(tmp_path):
    _open(f.kinds_pdf())
    by = _by_name()
    _set(by["nom"], "Jeanne Martin")
    _set(by["remarque"], "Ligne une\nLigne deux")
    _set(by["accord"], True)
    _set(by["optin"], True)
    _set(by["Nature/Résidence secondaire"], True)
    _set(by["Nature/Parts de SCI"], True)
    _set(by["ville"], "Lyon")
    _set(by["ville_libre"], "Nantes")
    _set(by["couleurs"], ["Rouge", "Bleu"])
    assert document.info()["undo_label"] == "Remplissage d'un champ"
    doc = _saved(tmp_path)
    assert _widget(doc, "nom").field_value == "Jeanne Martin"
    assert _widget(doc, "remarque").field_value == "Ligne une\nLigne deux"
    # each box takes its own export value, not "Yes"
    assert _widget(doc, "accord").field_value == "Oui"
    assert _widget(doc, "optin").field_value == "On"
    on = [n for n in f.NATURE if _widget(doc, "Nature", n).field_value not in ("Off", None, False)
          and doc.xref_get_key(_widget(doc, "Nature", n).xref, "AS")[1] != "/Off"]
    assert on == ["Parts de SCI"]
    assert _widget(doc, "ville").field_value == "Lyon"
    assert _widget(doc, "ville_libre").field_value == "Nantes"
    kind, value = doc.xref_get_key(_widget(doc, "couleurs").xref, "Parent")
    field = int(value.split()[0]) if kind == "xref" else _widget(doc, "couleurs").xref
    assert doc.xref_get_key(field, "V") == ("array", "[(Rouge)(Bleu)]")
    assert doc.xref_get_key(field, "I") == ("array", "[0 2]")
    doc.close()
    _open(open(tmp_path / "rempli.pdf", "rb").read())
    by = _by_name()
    assert by["couleurs"]["values"] == ["Rouge", "Bleu"]
    assert by["accord"]["value"] is True and by["Nature/Parts de SCI"]["value"] is True
    assert by["Nature/Résidence secondaire"]["value"] is False


def test_each_value_is_one_step_of_the_history():
    _open(f.kinds_pdf())
    by = _by_name()
    _set(by["couleurs"], ["Vert"])
    _set(by["couleurs"], ["Vert", "Jaune"])
    assert _by_name()["couleurs"]["values"] == ["Vert", "Jaune"]
    document.undo()
    assert _by_name()["couleurs"]["values"] == ["Vert"]
    document.redo()
    assert _by_name()["couleurs"]["values"] == ["Vert", "Jaune"]


def _pixels(page, rect, zoom=2):
    pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), clip=pymupdf.Rect(rect), alpha=False)
    data = pix.samples
    return sum(1 for i in range(0, len(data), 3) if data[i] < 128 and data[i + 1] < 128 and data[i + 2] < 128)


def _blue(page, rect, zoom=2):
    pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), clip=pymupdf.Rect(rect), alpha=False)
    data = pix.samples
    return sum(1 for i in range(0, len(data), 3) if data[i + 2] > 200 and data[i] < 190)


def test_appearance_regenerated_check_dot_and_chosen_lines_seen_in_the_rendering():
    _open(f.kinds_pdf())
    by = _by_name()
    with document.locked() as doc:
        before_box = _pixels(doc[0], by["accord"]["rect"])
        before_dot = _pixels(doc[0], by["Nature/Parts de SCI"]["rect"])
        before_list = _blue(doc[0], by["couleurs"]["rect"])
    _set(by["accord"], True)
    _set(by["Nature/Parts de SCI"], True)
    _set(by["couleurs"], ["Vert"])
    with document.locked() as doc:
        assert _pixels(doc[0], by["accord"]["rect"]) > before_box + 10
        assert _pixels(doc[0], by["Nature/Parts de SCI"]["rect"]) > before_dot + 10
        assert _blue(doc[0], by["couleurs"]["rect"]) > before_list + 100
        # the options of the list are still written in the appearance
        assert "Vert" in doc[0].get_text("text", clip=pymupdf.Rect(by["couleurs"]["rect"]))
    _set(by["accord"], False)
    with document.locked() as doc:
        assert _pixels(doc[0], by["accord"]["rect"]) <= before_box + 2


# ---- refusals ---------------------------------------------------------------------------

BAD = {
    "string": "x",
    "huge integer": 10 ** 40,
    "non finite float": float("inf"),
    "list": ["a"],
    "object": {"a": 1},
    "missing": None,
}


@pytest.mark.parametrize("bad", list(BAD), ids=list(BAD))
@pytest.mark.parametrize("name", ["accord", "Nature/Parts de SCI", "ville_libre", "couleurs", "remarque", "ville"])
def test_every_bad_input_refused_with_a_code_and_no_change(name, bad):
    _open(f.kinds_pdf())
    field = _by_name()[name]
    value = BAD[bad]
    good = {("remarque", "string"), ("ville_libre", "string")}
    if (name, bad) in good:
        pytest.skip("a valid value of this kind")
    rev = document.info()["revision"]
    with pytest.raises(DocumentError) as err:
        with document.locked() as doc:
            overlay.check_field(doc, field["page"], field["xref"], value)
    assert err.value.code == "invalid_value" and err.value.status == 400
    assert document.info()["revision"] == rev and not document.info()["can_undo"]


@pytest.mark.parametrize("value", [["Rouge", "Rouge"], ["Rouge", 1], ["Violet"], list(f.COLOURS) + ["Rouge"]])
def test_multiple_choice_list_refuses_repeats_strangers_and_more_than_its_options(value):
    _open(f.kinds_pdf())
    field = _by_name()["couleurs"]
    with pytest.raises(DocumentError) as err:
        with document.locked() as doc:
            overlay.check_field(doc, 0, field["xref"], value)
    assert err.value.code == "invalid_value"


def test_text_longer_than_maxlen_refused_not_cut():
    _open(f.kinds_pdf())
    field = _by_name()["remarque"]
    with document.locked() as doc:
        assert overlay.check_field(doc, 0, field["xref"], "x" * 40)["value"] == "x" * 40
        with pytest.raises(DocumentError) as err:
            overlay.check_field(doc, 0, field["xref"], "x" * 41)
    assert err.value.code == "invalid_value"


def test_editable_combo_takes_a_free_text_of_one_line_only():
    _open(f.kinds_pdf())
    field = _by_name()["ville_libre"]
    for value in ("a\nb", "a\x00b", "x" * (overlay.MAX_TEXT + 1)):
        with pytest.raises(DocumentError):
            with document.locked() as doc:
                overlay.check_field(doc, 0, field["xref"], value)


def test_read_only_field_refused():
    _open(f.readonly_pdf())
    for name in ("fixe", "case_fixe"):
        field = _by_name()[name]
        with pytest.raises(DocumentError) as err:
            with document.locked() as doc:
                overlay.check_field(doc, 0, field["xref"], True if name == "case_fixe" else "x")
        assert err.value.code == "field_readonly"


def _post(server, body):
    data = body if isinstance(body, bytes) else json.dumps(body).encode()
    req = urllib.request.Request(server.url + "/api/overlay/field", data=data, method="POST",
                                 headers={**server.headers(), "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, json.load(r)
    except urllib.error.HTTPError as e:
        return e.code, json.load(e)


def _get_fields(server):
    req = urllib.request.Request(server.url + "/api/overlay/fields", headers=server.headers())
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.load(r)


@pytest.mark.parametrize("raw", [
    b'{"page": 0, "xref": XREF, "value": 1e999, "doc_token": "TOKEN"}',
    b'{"page": 0, "xref": XREF, "value": NaN, "doc_token": "TOKEN"}',
    b'{"page": 0, "xref": XREF, "value": 1' + b"0" * 400 + b', "doc_token": "TOKEN"}',
    b'{"page": 0, "xref": XREF, "value": {"a": [1]}, "doc_token": "TOKEN"}',
    b'{"page": 0, "xref": XREF, "doc_token": "TOKEN"}',
    b'{"page": 0, "xref": XREF, "value": ["\\ud800"], "doc_token": "TOKEN"}',
    b'{"page": 0, "xref": XREF, "value": [[["Rouge"]]], "doc_token": "TOKEN"}',
])
def test_the_route_refuses_bad_values_of_the_list_in_a_coded_error_never_a_500(make_server, raw):
    server = make_server()
    _open(f.kinds_pdf())
    listed = _get_fields(server)
    field = next(x for x in listed["fields"] if x["name"] == "couleurs")
    body = raw.replace(b"XREF", str(field["xref"]).encode()).replace(b"TOKEN", listed["doc_token"].encode())
    status, reply = _post(server, body)
    assert 400 <= status < 500, (status, reply)
    assert reply.get("error"), reply
    assert not document.info()["can_undo"]


def test_the_route_writes_a_multiple_choice_and_lists_others(make_server):
    server = make_server()
    _open(f.kinds_pdf())
    listed = _get_fields(server)
    assert listed["others"] == []
    field = next(x for x in listed["fields"] if x["name"] == "couleurs")
    status, info = _post(server, {"page": 0, "xref": field["xref"], "value": ["Bleu", "Rouge"],
                                  "doc_token": listed["doc_token"]})
    assert status == 200 and info["undo_label"] == "Remplissage d'un champ"
    again = next(x for x in _get_fields(server)["fields"] if x["name"] == "couleurs")
    assert again["values"] == ["Bleu", "Rouge"] and again["value"] == "Bleu"


# ---- lot D2: signature field, push button, JavaScript ------------------------------------

def test_others_carry_the_rectangle_and_the_caption_of_the_push_button():
    _open(f.button_pdf())
    with document.locked() as doc:
        (button,) = overlay.other_widgets(doc)
    assert button["kind"] == "button" and button["caption"] == "Envoyer"
    assert button["rect"] == [50.0, 120.0, 150.0, 140.0]
    _open(f.signature_pdf())
    with document.locked() as doc:
        (sig,) = overlay.other_widgets(doc)
    assert sig["kind"] == "signature" and sig["rect"] == [50.0, 120.0, 250.0, 180.0]
    assert "caption" not in sig


@pytest.mark.parametrize("build, expected", [
    ("javascript_pdf", True),        # OpenAction of the catalog and actions of a field
    ("javascript_calc_pdf", True),   # format, keystroke, calculation
    ("javascript_page_pdf", True),   # additional action of the page only
    ("javascript_names_pdf", True),  # name tree Names/JavaScript only
    ("kinds_pdf", False),
    ("signature_pdf", False),
    ("button_pdf", False),
])
def test_javascript_found_wherever_it_lives(build, expected):
    _open(getattr(f, build)())
    with document.locked() as doc:
        assert overlay.has_javascript(doc) is expected


def test_javascript_is_never_run_a_format_and_a_calculation_do_not_apply(tmp_path):
    _open(f.javascript_calc_pdf())
    montant = _by_name()["montant"]
    _set(montant, "3")
    by = _by_name()
    # Since step 30 (recette 30, point 10, demand of the human of 2026-11-20) the Editor
    # applies a standard format itself, without running its script: AFNumber_Format(2, 0)
    # writes 3.00. The calculation, a script of no standard format, still never runs.
    assert by["montant"]["value"] == "3.00"
    assert by["total"]["value"] == ""     # no calculation: not 6
    doc = _saved(tmp_path)
    page = doc[0]
    assert page.get_text("text", clip=_widget(doc, "montant").rect).strip() == "3.00"
    assert page.get_text("text", clip=_widget(doc, "total").rect).strip() == ""
    assert pymupdf.mupdf.pdf_js_supported(pymupdf.mupdf.pdf_document_from_fz_document(doc)) == 0


def test_open_id_kept_by_a_write_and_an_undo_new_at_each_opening():
    _open(f.javascript_pdf())
    with document.locked() as doc:
        first = overlay.open_id(doc)
    _set(_by_name()["montant"], "12")
    document.undo()
    with document.locked() as doc:
        assert overlay.open_id(doc) == first
        assert overlay.has_javascript(doc) is True  # the document object of the undo is read again
    _open(f.javascript_pdf(), name="encore.pdf")
    with document.locked() as doc:
        assert overlay.open_id(doc) != first


def test_the_route_tells_javascript_and_the_opening(make_server):
    server = make_server()
    _open(f.javascript_pdf())
    listed = _get_fields(server)
    assert listed["javascript"] is True and listed["open_id"]
    assert [o["kind"] for o in listed["others"]] == []
    _open(f.signature_pdf())
    again = _get_fields(server)
    assert again["javascript"] is False and again["open_id"] != listed["open_id"]
    assert [o["kind"] for o in again["others"]] == ["signature"]

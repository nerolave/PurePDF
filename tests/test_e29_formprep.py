"""Step 29, lot B: the engine and routes of « Préparer » (recette 29, points 4, 6 to 8, 10 to 17, 19, 20).

Through the real routes (``make_server``, the launch token, JSON bodies) and the
real history (``/api/document/undo`` and ``redo``), on the forms of
``fixtures/e29_pdfs.py``; every file saved is read back by PyMuPDF from disk.
A precondition of a test raises RuntimeError, never AssertionError.
"""

from __future__ import annotations

import http.client
import json
import re

import pymupdf
import pytest

from app.engine import document, formprep, overlay
from fixtures import e29_pdfs as f


# ---- helpers --------------------------------------------------------------------------

class Api:
    def __init__(self, server):
        self.server = server

    def call(self, path: str, body=None):
        data = None if body is None else json.dumps(body).encode()
        # one connection per call, kept alive as the page keeps its own: with "Connection: close"
        # (urllib) the server closes after its reply, and a body it never reads (undo, redo), sent
        # late on a loaded machine, resets the connection (WinError 10054 or 10053; third refused
        # closure of step 38, 2026-11-27)
        conn = http.client.HTTPConnection("127.0.0.1", self.server.port, timeout=30)
        try:
            conn.request("GET" if body is None else "POST", path, body=data,
                         headers={**self.server.headers(), "Content-Type": "application/json"})
            reply = conn.getresponse()
            return reply.status, json.load(reply)
        finally:
            conn.close()

    def fields(self) -> dict:
        status, reply = self.call("/api/formprep/fields")
        if status != 200:
            raise RuntimeError(f"GET /api/formprep/fields: {status} {reply}")
        return reply

    def write(self, op: str, **body):
        body.setdefault("doc_token", self.fields()["doc_token"])
        return self.call(f"/api/formprep/{op}", body)

    def ok(self, op: str, **body) -> dict:
        status, reply = self.write(op, **body)
        assert status == 200, (op, status, reply)
        return reply

    def field(self, name: str, page: int | None = None) -> dict:
        found = [x for x in self.fields()["fields"] if x["name"] == name and (page is None or x["page"] == page)]
        if not found:
            raise RuntimeError(f"no field {name!r} in {[x['name'] for x in self.fields()['fields']]}")
        return found[0]

    def overlay_fields(self) -> list:
        status, reply = self.call("/api/overlay/fields")
        if status != 200:
            raise RuntimeError(reply)
        return reply["fields"]

    def fill(self, entry: dict, value):
        token = self.call("/api/overlay/fields")[1]["doc_token"]
        return self.call("/api/overlay/field", {"page": entry["page"], "xref": entry["xref"],
                                                "value": value, "doc_token": token})


@pytest.fixture
def api(make_server):
    return Api(make_server())


def _open(data: bytes, name: str = "formulaire.pdf") -> None:
    document.open_bytes(data, name=name)


def _saved(tmp_path, name: str = "prepare.pdf") -> pymupdf.Document:
    target = tmp_path / name
    document.save(str(target))
    return pymupdf.open(target)


def _reopen(tmp_path, api) -> None:
    """Save, then open the file written from disk, as « Enregistrer » then « Ouvrir » do."""
    target = tmp_path / "rouvert.pdf"
    document.save(str(target))
    document.open_path(str(target), discard=True)


def _refs(text: str) -> list[int]:
    return [int(x) for x in re.findall(r"(\d+) 0 R", text)]


def _acroform_fields(doc: pymupdf.Document) -> set[str]:
    """Full names of every terminal field reached from /AcroForm /Fields down /Kids,
    each with an appearance /AP on its widgets (point 19)."""
    names = set()

    def walk(xref: int, prefix: str) -> None:
        kind, title = doc.xref_get_key(xref, "T")
        name = f"{prefix}.{title}" if prefix and kind == "string" else (title if kind == "string" else prefix)
        kind, kids = doc.xref_get_key(xref, "Kids")
        sub = _refs(kids) if kind == "array" else []
        if doc.xref_get_key(xref, "Subtype")[1] == "/Widget":
            assert doc.xref_get_key(xref, "AP/N")[0] in ("xref", "dict"), name
            names.add(name)
        for kid in sub:
            walk(kid, name)

    kind, fields = doc.xref_get_key(doc.pdf_catalog(), "AcroForm/Fields")
    for xref in _refs(fields) if kind == "array" else []:
        walk(xref, "")
    return names


_PAGES_KEPT = []  # a widget holds its page by a weak reference


def _widget(doc: pymupdf.Document, name: str, page: int | None = None) -> pymupdf.Widget:
    for p in doc:
        if page is not None and p.number != page:
            continue
        for w in p.widgets():
            if w.field_name == name:
                _PAGES_KEPT.append(p)
                return w
    raise AssertionError(f"no widget {name!r}")


def _undo_names() -> tuple:
    info = document.info()
    return info["undo_label"], len(document._s.undo)


# ---- creation of the five kinds -------------------------------------------------------

DEFAULTS = {"text": (150, 22), "checkbox": (14, 14), "radio": (14, 14), "combobox": (150, 22),
            "listbox": (150, 60)}


def test_each_kind_created_named_with_appearance_and_in_acroform_after_reopening(api, tmp_path):
    _open(f.no_field_pdf())
    made = {}
    for i, (kind, (w, h)) in enumerate(DEFAULTS.items()):
        reply = api.ok("create", page=0, kind=kind, rect=[72, 100 + 80 * i, 72 + w, 100 + 80 * i + h])
        made[kind] = reply["field"]
        assert reply["undo_label"] == f"Créer le champ {reply['field']['name']}"
    assert [made[k]["name"] for k in DEFAULTS] == ["Texte1", "Case1", "Radio1", "Deroulante1", "Liste1"]
    assert made["checkbox"]["props"]["export"] == "Oui"
    assert made["radio"]["props"]["export"] == "Choix1"
    assert made["radio"]["group"] == "Radio1"
    assert made["combobox"]["props"]["choices"] == [] and made["listbox"]["props"]["choices"] == []
    p = made["text"]["props"]
    assert (p["font"], p["size"], p["color"], p["border_color"], p["border_width"], p["fill_color"]) == \
        ("Helvetica", 0, "#000000", "#000000", 1, None)
    doc = _saved(tmp_path)
    assert _acroform_fields(doc) == {"Texte1", "Case1", "Radio1", "Deroulante1", "Liste1"}
    kinds = {"Texte1": "Text", "Case1": "CheckBox", "Radio1": "RadioButton", "Deroulante1": "ComboBox",
             "Liste1": "ListBox"}
    for name, kind in kinds.items():
        w = _widget(doc, name)
        assert w.field_type_string == kind
        assert doc.xref_get_key(w.xref, "AP/N")[0] in ("xref", "dict"), name
        entry = made[[k for k in DEFAULTS if made[k]["name"] == name][0]]
        assert list(w.rect) == pytest.approx(entry["rect"], abs=0.01)
    assert _widget(doc, "Case1").on_state() == "Oui"


def test_free_names_skip_a_name_the_pdf_uses(api):
    _open(f.other_software_form())
    reply = api.ok("create", page=0, kind="text", rect=[300, 600, 450, 622])
    assert reply["field"]["name"] == "Texte2"  # Texte1 is a field of the PDF
    reply = api.ok("create", page=0, kind="text", rect=[300, 560, 450, 582])
    assert reply["field"]["name"] == "Texte3"
    assert api.ok("create", page=0, kind="checkbox", rect=[300, 520, 314, 534])["field"]["name"] == "Case1"


def test_rectangle_normalized_moved_into_the_page_shrunk_and_refused_under_six_points(api):
    _open(f.no_field_pdf())
    w, h = 595, 842
    r = api.ok("create", page=0, kind="text", rect=[222, 122, 72, 100])["field"]["rect"]
    assert r == pytest.approx([72, 100, 222, 122])
    r = api.ok("create", page=0, kind="text", rect=[w - 50, h - 10, w + 100, h + 12])["field"]["rect"]
    assert r == pytest.approx([w - 150, h - 22, w, h])
    r = api.ok("create", page=0, kind="listbox", rect=[-100, -50, 1000, 30])["field"]["rect"]
    assert r == pytest.approx([0, 0, w, 80])
    before = _undo_names()
    for rect in ([10, 10, 15, 40], [10, 10, 40, 15.9]):
        status, reply = api.write("create", page=0, kind="text", rect=rect)
        assert (status, reply["error"]) == (400, "formprep_too_small"), reply
    assert _undo_names() == before


def test_a_field_created_on_a_turned_page_reads_straight(api, tmp_path):
    _open(f.rotated_pages_pdf())
    for page, rotation in ((1, 90), (2, 180), (3, 270)):
        # wide on the page shown: tall in the unrotated page at 90 and 270 degrees
        rect = [200, 200, 222, 350] if rotation in (90, 270) else [200, 200, 350, 222]
        field = api.ok("create", page=page, kind="text", rect=rect)["field"]
        api.ok("props", page=page, xref=field["xref"], props={"default": "Bonjour", "size": 12})
    doc = _saved(tmp_path)
    for page, rotation in ((1, 90), (2, 180), (3, 270)):
        p = doc[page]
        w = next(p.widgets())
        assert doc.xref_get_key(w.xref, "MK/R") == ("int", str(rotation))
        # The page as shown: its text, through the rotation of the page, runs left to right.
        lines = [line for b in p.get_text("dict")["blocks"] for line in b.get("lines", [])
                 if "Bonjour" in "".join(s["text"] for s in line["spans"])]
        if not lines:
            raise RuntimeError(f"no line Bonjour on page {page}: {p.get_text()!r}")
        dx, dy = lines[0]["dir"]
        m = p.rotation_matrix
        shown = (dx * m.a + dy * m.c, dx * m.b + dy * m.d)
        assert shown == pytest.approx((1, 0), abs=1e-3), (rotation, lines[0]["dir"])


# ---- properties -----------------------------------------------------------------------

def test_each_property_written_then_read_back_after_reopening(api, tmp_path):
    _open(f.no_field_pdf())
    made = {k: api.ok("create", page=0, kind=k, rect=[72, 100 + 80 * i, 72 + w, 100 + 80 * i + h])["field"]
            for i, (k, (w, h)) in enumerate(DEFAULTS.items())}
    common = {"tooltip": "Aide du champ", "required": True, "readonly": True, "font": "Courier", "size": 9,
              "color": "#336699", "border_color": "#ff0000", "border_width": 2, "fill_color": "#ffffcc"}
    wanted = {
        "text": {**common, "multiline": True, "maxlen": 40, "default": "Valeur par défaut"},
        "checkbox": {**common, "font": "Times", "export": "Accepte", "default_on": True},
        "radio": {**common, "export": "Premier", "default_on": True},
        "combobox": {**common, "choices": [{"label": "Paris", "export": "75"}, {"label": "Lyon", "export": "Lyon"}],
                     "default": "75", "editable": True},
        "listbox": {**common, "border_color": None, "fill_color": None,
                    "choices": [{"label": "Un", "export": "Un"}, {"label": "Deux", "export": "Deux"}],
                    "default": "Deux"},
    }
    for kind, props in wanted.items():
        before = len(document._s.undo)
        reply = api.ok("props", page=0, xref=made[kind]["xref"], props=props)
        assert len(document._s.undo) == before + 1  # one step for the whole set
        assert reply["undo_label"] == f"Modifier le champ {made[kind]['name']}"
    _reopen(tmp_path, api)
    for kind, props in wanted.items():
        read = api.field(made[kind]["name"])["props"]
        for key, value in props.items():
            assert read[key] == value, (kind, key, read[key], value)
    by_name = {x["name"]: x for x in api.overlay_fields()}
    text = by_name["Texte1"]
    assert (text["value"], text["readonly"], text["multiline"], text["maxlen"]) == \
        ("Valeur par défaut", True, True, 40)
    assert by_name["Case1"]["value"] is True  # on by default, the field not filled otherwise
    assert by_name["Deroulante1"]["editable"] is True
    assert by_name["Deroulante1"]["options"] == [{"value": "75", "label": "Paris"}, {"value": "Lyon", "label": "Lyon"}]
    doc = pymupdf.open(document._s.path)
    w = _widget(doc, "Texte1")
    assert w.text_font == "Cour" and w.text_fontsize == 9 and w.field_label == "Aide du champ"
    assert doc.xref_get_key(w.xref, "AP/N")[0] == "xref"


def test_a_property_changes_the_fill_panel_and_maxlen_zero_removes_the_limit(api):
    _open(f.no_field_pdf())
    field = api.ok("create", page=0, kind="text", rect=[72, 100, 222, 122])["field"]
    api.ok("props", page=0, xref=field["xref"], props={"maxlen": 5})
    entry = next(x for x in api.overlay_fields() if x["name"] == "Texte1")
    assert entry["maxlen"] == 5
    status, reply = api.fill(entry, "123456")
    assert status == 400 and reply["error"] == "invalid_value"
    assert api.fill(entry, "12345")[0] == 200
    api.ok("props", page=0, xref=field["xref"], props={"maxlen": 0})
    assert next(x for x in api.overlay_fields() if x["name"] == "Texte1")["maxlen"] == 0
    with document.locked() as doc:
        assert doc.xref_get_key(field["xref"], "MaxLen")[0] == "null"
        parent = int(doc.xref_get_key(field["xref"], "Parent")[1].split()[0])
        assert doc.xref_get_key(parent, "MaxLen")[0] == "null"
    # The value filled (« 12345 ») is not the old default: a new default leaves it.
    api.ok("props", page=0, xref=field["xref"], props={"default": "abc"})
    assert next(x for x in api.overlay_fields() if x["name"] == "Texte1")["value"] == "12345"
    assert api.field("Texte1")["props"]["default"] == "abc"


def test_read_only_set_in_prepare_is_refused_in_fill(api):
    _open(f.no_field_pdf())
    field = api.ok("create", page=0, kind="checkbox", rect=[72, 100, 86, 114])["field"]
    api.ok("props", page=0, xref=field["xref"], props={"readonly": True})
    entry = next(x for x in api.overlay_fields() if x["name"] == "Case1")
    status, reply = api.fill(entry, True)
    assert status == 409 and reply["error"] == "field_readonly"


def test_rename_alone_is_named_rename_and_fill_sees_the_new_name(api):
    _open(f.no_field_pdf())
    field = api.ok("create", page=0, kind="text", rect=[72, 100, 222, 122])["field"]
    reply = api.ok("props", page=0, xref=field["xref"], props={"name": "Nom"})
    assert reply["undo_label"] == "Renommer le champ Texte1"
    assert reply["field"]["name"] == "Nom"
    assert [x["name"] for x in api.overlay_fields()] == ["Nom"]


REFUSALS = [
    ({"name": ""}, "formprep_name_empty"),
    ({"name": "   "}, "formprep_name_empty"),
    ({"name": "a.b"}, "formprep_name_dot"),
    ({"name": "Autre"}, "formprep_name_taken"),
    ({"font": "Arial"}, "formprep_bad_font"),
    ({"color": "rouge"}, "bad_color"),
    ({"border_color": "#12345"}, "bad_color"),
    # out of bounds: formprep_bounds since step 30 (B06, demand of the human of 2026-11-20)
    ({"size": 1}, "formprep_bounds"),
    ({"size": 145}, "formprep_bounds"),
    ({"border_width": 13}, "formprep_bounds"),
    ({"maxlen": -1}, "formprep_bounds"),
    ({"maxlen": 10001}, "formprep_bounds"),
    ({"size": "grand"}, "invalid_input"),
    ({"maxlen": 2.5}, "invalid_input"),
    ({"inconnu": 1}, "invalid_input"),
    ({"choices": []}, "invalid_input"),  # a text field has no choices
    ({"required": "oui"}, "invalid_input"),
]


@pytest.mark.parametrize("props, code", REFUSALS)
def test_each_refusal_of_a_property_writes_nothing(api, props, code):
    _open(f.no_field_pdf())
    field = api.ok("create", page=0, kind="text", rect=[72, 100, 222, 122])["field"]
    api.ok("create", page=0, kind="text", rect=[72, 200, 222, 222])
    other = api.field("Texte2")
    api.ok("props", page=0, xref=other["xref"], props={"name": "Autre"})
    before, revision, data = _undo_names(), document.info()["revision"], document._snapshot(document._s.doc)
    status, reply = api.write("props", page=0, xref=field["xref"], props=props)
    assert reply["error"] == code, reply
    assert 400 <= status < 500
    assert _undo_names() == before and document.info()["revision"] == revision
    assert document._snapshot(document._s.doc) == data
    assert api.field("Texte1")["name"] == "Texte1"


@pytest.mark.parametrize("choices, code", [
    ([{"label": "A"}, {"label": ""}], "formprep_choice_empty"),
    ([{"label": "A"}, {"label": "A", "export": "B"}], "formprep_choice_duplicate"),
    ([{"label": "A", "export": "X"}, {"label": "B", "export": "X"}], "formprep_choice_duplicate"),
])
def test_empty_or_repeated_choices_refused(api, choices, code):
    _open(f.no_field_pdf())
    field = api.ok("create", page=0, kind="combobox", rect=[72, 100, 222, 122])["field"]
    before = _undo_names()
    status, reply = api.write("props", page=0, xref=field["xref"], props={"choices": choices})
    assert (status, reply["error"]) == (400, code)
    assert _undo_names() == before


def test_other_refusals_unknown_widget_stale_token_and_unknown_group(api):
    _open(f.no_field_pdf())
    field = api.ok("create", page=0, kind="radio", rect=[72, 100, 86, 114])["field"]
    before = _undo_names()
    status, reply = api.write("props", page=0, xref=99999, props={"name": "x"})
    assert (status, reply["error"]) == (404, "formprep_no_field")
    status, reply = api.write("delete", page=0, xref=99999)
    assert (status, reply["error"]) == (404, "formprep_no_field")
    status, reply = api.write("rect", page=0, xref=field["xref"], rect=[0, 0, 20, 20], doc_token="ancien")
    assert (status, reply["error"]) == (409, "stale_document")
    status, reply = api.write("props", page=0, xref=field["xref"], props={"group": "Inconnu"})
    assert (status, reply["error"]) == (400, "formprep_no_group")
    status, reply = api.write("create", page=0, kind="radio", rect=[72, 200, 86, 214], group=99999)
    assert (status, reply["error"]) == (400, "formprep_no_group")
    status, reply = api.write("create", page=0, kind="carre", rect=[72, 200, 86, 214])
    assert (status, reply["error"]) == (400, "invalid_input")
    assert _undo_names() == before


# ---- history -------------------------------------------------------------------------

def test_each_gesture_is_one_step_undone_and_redone(api):
    _open(f.no_field_pdf())
    xref = api.ok("create", page=0, kind="text", rect=[72, 100, 222, 122])["field"]["xref"]
    steps = [
        ("rect", {"rect": [100, 100, 250, 122]}, "Déplacer le champ Texte1"),
        ("rect", {"rect": [100, 100, 300, 140]}, "Redimensionner le champ Texte1"),
        ("props", {"props": {"tooltip": "aide"}}, "Modifier le champ Texte1"),
        ("delete", {}, "Supprimer le champ Texte1"),
    ]
    for op, body, label in steps:
        count = len(document._s.undo)
        reply = api.ok(op, page=0, xref=xref, **body)
        assert reply["undo_label"] == label and len(document._s.undo) == count + 1
    assert reply["field"] is None and api.fields()["fields"] == []
    status, undone = api.call("/api/document/undo", {})
    assert status == 200 and undone["redo_label"] == "Supprimer le champ Texte1"
    assert api.field("Texte1")["props"]["tooltip"] == "aide"
    api.call("/api/document/undo", {})
    assert api.field("Texte1")["props"]["tooltip"] == ""
    api.call("/api/document/undo", {})
    assert api.field("Texte1")["rect"] == pytest.approx([100, 100, 250, 122])
    status, redone = api.call("/api/document/redo", {})
    assert status == 200 and redone["undo_label"] == "Redimensionner le champ Texte1"
    assert api.field("Texte1")["rect"] == pytest.approx([100, 100, 300, 140])


def test_a_move_keeps_the_appearance_stream_and_a_resize_redraws_it(api):
    _open(f.other_software_form())
    field = api.field("client.nom")
    with document.locked() as doc:
        ap = doc.xref_get_key(field["xref"], "AP/N")[1]
        stream = doc.xref_stream(int(ap.split()[0]))
    api.ok("rect", page=0, xref=field["xref"], rect=[80, 130, 280, 152])
    with document.locked() as doc:
        assert doc.xref_get_key(field["xref"], "AP/N")[1] == ap
        assert doc.xref_stream(int(ap.split()[0])) == stream
    api.ok("rect", page=0, xref=field["xref"], rect=[80, 130, 300, 160])
    with document.locked() as doc:
        bbox = doc.xref_get_key(int(doc.xref_get_key(field["xref"], "AP/N")[1].split()[0]), "BBox")[1]
    assert bbox.replace("[", "").replace("]", "").split()[2:] == ["220", "30"]


# ---- radio groups ---------------------------------------------------------------------

def test_radio_groups_join_move_new_group_and_one_button_on_at_a_time(api, tmp_path):
    _open(f.no_field_pdf())
    first = api.ok("create", page=0, kind="radio", rect=[72, 100, 86, 114])["field"]
    second = api.ok("create", page=0, kind="radio", rect=[100, 100, 114, 114], group=first["xref"])
    assert second["undo_label"] == "Créer le champ Radio1"
    second = second["field"]
    assert (second["name"], second["group"], second["widgets"], second["props"]["export"]) == \
        ("Radio1", "Radio1", 2, "Choix2")
    third = api.ok("create", page=0, kind="radio", rect=[128, 100, 142, 114], group=first["xref"])["field"]
    assert third["props"]["export"] == "Choix3"
    with document.locked() as doc:
        assert _acroform_fields(doc) == {"Radio1"}
        parent = doc.xref_get_key(second["xref"], "Parent")[1]
        assert parent == doc.xref_get_key(first["xref"], "Parent")[1]
    # Exclusive in « Remplir »: choosing one leaves the others off.
    radios = [x for x in api.overlay_fields() if x["kind"] == "radio"]
    assert api.fill(radios[1], True)[0] == 200
    assert [x["value"] for x in api.overlay_fields()] == [False, True, False]
    # A new group: the button leaves Radio1 (which keeps its two others).
    reply = api.ok("props", page=0, xref=third["xref"], props={"group": ""})
    assert reply["field"]["group"] == "Radio2" and reply["field"]["widgets"] == 1
    assert api.field("Radio1")["widgets"] == 2
    # Back into Radio1 with an export taken there: renamed to a free Choix<n>.
    api.ok("props", page=0, xref=third["xref"], props={"export": "Choix1"})
    reply = api.ok("props", page=0, xref=third["xref"], props={"group": "Radio1"})
    assert reply["field"]["group"] == "Radio1" and reply["field"]["props"]["export"] == "Choix3"
    with document.locked() as doc:
        assert _acroform_fields(doc) == {"Radio1"}  # the empty Radio2 went
    # Default on: one button at most in the group.
    api.ok("props", page=0, xref=first["xref"], props={"default_on": True})
    api.ok("props", page=0, xref=second["xref"], props={"default_on": True})
    defaults = [x["props"]["default_on"] for x in api.fields()["fields"]]
    assert defaults == [False, True, False]
    _reopen(tmp_path, api)
    radios = [x for x in api.overlay_fields() if x["kind"] == "radio"]
    assert len(radios) == 3 and sum(x["value"] for x in radios) == 1
    assert api.fill(radios[2], True)[0] == 200
    assert [x["value"] for x in api.overlay_fields()] == [False, False, True]


def test_renaming_a_radio_renames_its_whole_group(api):
    _open(f.other_software_form())
    civ = [x for x in api.fields()["fields"] if x["name"] == "civilite"]
    reply = api.ok("props", page=0, xref=civ[2]["xref"], props={"name": "titre"})
    assert reply["undo_label"] == "Renommer le champ civilite"
    assert [x["name"] for x in api.fields()["fields"] if x["kind"] == "radio"] == ["titre"] * 3


def test_delete_one_button_of_a_group_then_the_last_takes_the_field(api, tmp_path):
    _open(f.other_software_form())
    civ = [x for x in api.fields()["fields"] if x["name"] == "civilite"]
    for i, x in enumerate(civ):
        reply = api.ok("delete", page=0, xref=x["xref"])
        assert reply["undo_label"] == "Supprimer le champ civilite"
        left = [y for y in api.fields()["fields"] if y["name"] == "civilite"]
        assert len(left) == 2 - i
    doc = _saved(tmp_path)
    assert "civilite" not in _acroform_fields(doc)
    assert "client.nom" in _acroform_fields(doc)


# ---- fields of the PDF ---------------------------------------------------------------

def test_fields_of_the_pdf_are_listed_with_their_names_kinds_and_properties(api):
    _open(f.other_software_form())
    listed = api.fields()
    assert listed["xfa"] is False and listed["editable"] is True and listed["reason"] is None
    names = [(x["name"], x["kind"], x["page"]) for x in listed["fields"]]
    assert names == [("client.nom", "text", 0), ("client.prenom", "text", 0), ("Texte1", "text", 0),
                     ("accord", "checkbox", 0), ("civilite", "radio", 0), ("civilite", "radio", 0),
                     ("civilite", "radio", 0), ("pays", "combobox", 0), ("langue", "listbox", 0),
                     ("reference", "text", 0), ("reference", "text", 1), ("remarque", "text", 1),
                     ("signature_client", "signature", 2), ("imprimer", "button", 2)]
    by = {(x["name"], x["page"]): x for x in listed["fields"]}
    nom = by[("client.nom", 0)]
    assert (nom["partial"], nom["parent"], nom["widgets"], nom["limited"]) == ("nom", "client", 1, False)
    assert nom["props"]["required"] and nom["props"]["tooltip"] == "Nom du client"
    assert (nom["props"]["border_color"], nom["props"]["fill_color"]) == ("#0000ff", "#e5e5ff")
    prenom = by[("client.prenom", 0)]["props"]
    assert (prenom["font"], prenom["size"], prenom["multiline"], prenom["maxlen"]) == ("Times", 10, True, 20)
    assert by[("pays", 0)]["props"]["choices"] == [{"label": t, "export": e} for e, t in f.COUNTRIES]
    assert by[("pays", 0)]["props"]["default"] == "FR"
    assert by[("reference", 0)]["widgets"] == 2 and by[("reference", 1)]["widgets"] == 2
    civ = [x for x in listed["fields"] if x["kind"] == "radio"]
    assert [x["props"]["export"] for x in civ] == list(f.CIVILITY) and {x["widgets"] for x in civ} == {3}
    # an empty signature field takes its tooltip, border and fill since step 30 (demand of
    # the human of 2026-11-20); the push button stays limited
    sig = by[("signature_client", 2)]
    assert sig["limited"] is False and set(sig["props"]) == {"tooltip", "border_color", "border_width",
                                                              "fill_color"}
    assert by[("imprimer", 2)]["limited"] is True and by[("imprimer", 2)]["props"] == {}


def test_fields_of_the_pdf_moved_renamed_changed_keep_their_values_and_untouched_properties(api, tmp_path):
    _open(f.other_software_form())
    nom = api.field("client.nom")
    api.ok("rect", page=0, xref=nom["xref"], rect=[90, 130, 290, 152])
    reply = api.ok("props", page=0, xref=nom["xref"], props={"name": "nom_famille"})
    assert reply["field"]["name"] == "client.nom_famille" and reply["field"]["parent"] == "client"
    api.ok("props", page=0, xref=nom["xref"], props={"color": "#aa0000"})
    pays = api.field("pays")
    # A new choice is added; the untouched ones keep their distinct export values.
    choices = pays["props"]["choices"] + [{"label": "Italie", "export": "Italie"}]
    api.ok("props", page=0, xref=pays["xref"], props={"choices": choices, "tooltip": "Pays"})
    accord = api.field("accord")
    api.ok("props", page=0, xref=accord["xref"], props={"required": True})
    _reopen(tmp_path, api)
    values = {x["name"]: x["value"] for x in api.overlay_fields()}
    assert values["client.nom_famille"] == "Dupont" and values["client.prenom"] == "Jean"
    assert values["pays"] == "BE" and values["accord"] is True and values["Texte1"] == "Deja la"
    read = api.field("client.nom_famille")
    assert read["rect"] == pytest.approx([90, 130, 290, 152])
    p = read["props"]
    assert (p["color"], p["required"], p["tooltip"], p["border_color"], p["fill_color"]) == \
        ("#aa0000", True, "Nom du client", "#0000ff", "#e5e5ff")
    pays = api.field("pays")["props"]
    assert pays["choices"][:3] == [{"label": t, "export": e} for e, t in f.COUNTRIES]
    assert pays["default"] == "FR" and pays["tooltip"] == "Pays"
    # The two hierarchical kids still share their parent node « client ».
    doc = pymupdf.open(document._s.path)
    assert {"client.nom_famille", "client.prenom"} <= _acroform_fields(doc)


def test_a_field_on_two_pages_moves_one_widget_and_changes_properties_for_both(api, tmp_path):
    _open(f.other_software_form())
    first, second = (api.field("reference", page) for page in (0, 1))
    api.ok("rect", page=1, xref=second["xref"], rect=[110, 400, 132, 550])
    assert api.field("reference", 0)["rect"] == pytest.approx(first["rect"])
    api.ok("props", page=0, xref=first["xref"], props={"readonly": True, "name": "ref"})
    _reopen(tmp_path, api)
    both = [x for x in api.fields()["fields"] if x["name"] == "ref"]
    assert [x["page"] for x in both] == [0, 1]
    assert all(x["props"]["readonly"] for x in both)
    assert both[1]["rect"] == pytest.approx([110, 400, 132, 550])
    assert {x["value"] for x in api.overlay_fields() if x["name"] == "ref"} == {"REF-42"}


def test_delete_one_widget_of_the_field_on_two_pages_keeps_the_other(api, tmp_path):
    _open(f.other_software_form())
    api.ok("delete", page=0, xref=api.field("reference", 0)["xref"])
    left = [x for x in api.fields()["fields"] if x["name"] == "reference"]
    assert [x["page"] for x in left] == [1] and left[0]["widgets"] == 1
    api.ok("delete", page=0, xref=api.field("client.nom")["xref"])
    api.ok("delete", page=0, xref=api.field("client.prenom")["xref"])
    doc = _saved(tmp_path)
    names = _acroform_fields(doc)
    assert "reference" in names and not any(n.startswith("client") for n in names)
    tops = _refs(doc.xref_get_key(doc.pdf_catalog(), "AcroForm/Fields")[1])
    assert all(doc.xref_get_key(x, "T")[1] != "client" for x in tops)


def test_signature_and_push_button_move_resize_and_delete_but_refuse_properties(api):
    _open(f.other_software_form())
    for name in ("signature_client", "imprimer"):
        field = api.field(name)
        before = _undo_names()
        if name == "imprimer":
            status, reply = api.write("props", page=2, xref=field["xref"], props={"tooltip": "x"})
            assert (status, reply["error"]) == (409, "formprep_limited")
            assert _undo_names() == before
        else:
            # an empty signature field takes a tooltip since step 30 (demand of the human of
            # 2026-11-20), and refuses a property of text
            status, reply = api.write("props", page=2, xref=field["xref"], props={"font": "Times"})
            assert (status, reply["error"]) == (400, "invalid_input")
            assert _undo_names() == before
            api.ok("props", page=2, xref=field["xref"], props={"tooltip": "x"})
            assert api.field(name)["props"]["tooltip"] == "x"
        r = field["rect"]
        api.ok("rect", page=2, xref=field["xref"], rect=[r[0] + 10, r[1], r[2] + 10, r[3]])
        api.ok("rect", page=2, xref=field["xref"], rect=[r[0], r[1], r[2] + 20, r[3] + 20])
        assert api.field(name)["rect"] == pytest.approx([r[0], r[1], r[2] + 20, r[3] + 20])
        api.ok("delete", page=2, xref=field["xref"])
    assert [x for x in api.fields()["fields"] if x["limited"]] == []


# ---- XFA and protection -----------------------------------------------------------------

@pytest.mark.parametrize("data, reason", [(f.xfa_form, "formprep_xfa"), (f.protected_form, "formprep_protected")])
def test_xfa_and_protected_forms_refuse_every_gesture(api, data, reason):
    _open(data())
    listed = api.fields()
    assert (listed["editable"], listed["reason"]) == (False, reason)
    field = listed["fields"][0]
    before = _undo_names()
    for op, body in (("create", {"kind": "text", "rect": [300, 300, 450, 322]}),
                     ("rect", {"xref": field["xref"], "rect": [80, 100, 280, 122]}),
                     ("props", {"xref": field["xref"], "props": {"tooltip": "x"}}),
                     ("delete", {"xref": field["xref"]})):
        status, reply = api.write(op, page=0, **body)
        assert (status, reply["error"]) == (409, reason), (op, reply)
    assert _undo_names() == before


def test_a_form_without_protection_nor_xfa_is_editable(api):
    _open(f.no_field_pdf())
    assert api.fields() == {**api.fields(), "xfa": False, "editable": True, "reason": None, "fields": []}


# ---- point 20 -----------------------------------------------------------------------------

def test_a_saved_pdf_keeps_its_text_and_image_after_gestures(api, tmp_path):
    _open(f.content_pdf())
    ville = api.field("ville")
    api.ok("rect", page=0, xref=ville["xref"], rect=[72, 400, 272, 422])
    made = api.ok("create", page=0, kind="combobox", rect=[300, 400, 450, 422])["field"]
    api.ok("props", page=0, xref=made["xref"], props={"choices": [{"label": "Oui"}, {"label": "Non"}]})
    api.ok("create", page=0, kind="checkbox", rect=[300, 500, 314, 514])
    doc = _saved(tmp_path)
    page = doc[0]
    assert f.CONTENT_TEXT in page.get_text()
    images = page.get_image_info()
    assert len(images) == 1 and list(images[0]["bbox"]) == pytest.approx(list(f.PNG_RECT), abs=0.5)
    assert _widget(doc, "ville").field_value == "Lyon"
    assert _acroform_fields(doc) == {"ville", "Deroulante1", "Case1"}


def test_the_route_module_is_discovered(api):
    status, reply = api.call("/api/formprep/fields")
    assert status == 409 or "error" in reply  # no document open: the coded refusal of the base


def test_choices_written_in_prepare_are_filled_in_fill_free_text_included(api, tmp_path):
    _open(f.no_field_pdf())
    combo = api.ok("create", page=0, kind="combobox", rect=[72, 100, 222, 122])["field"]
    listbox = api.ok("create", page=0, kind="listbox", rect=[72, 200, 222, 260])["field"]
    api.ok("props", page=0, xref=combo["xref"],
           props={"choices": [{"label": "Paris", "export": "75"}, {"label": "Lyon"}], "editable": True})
    api.ok("props", page=0, xref=listbox["xref"], props={"choices": [{"label": "Un"}, {"label": "Deux"}]})
    by = {x["name"]: x for x in api.overlay_fields()}
    assert api.fill(by["Deroulante1"], "75")[0] == 200
    assert api.fill(by["Liste1"], "Deux")[0] == 200
    assert api.fill(by["Liste1"], "Trois")[1]["error"] == "invalid_value"
    _reopen(tmp_path, api)
    by = {x["name"]: x for x in api.overlay_fields()}
    assert (by["Deroulante1"]["value"], by["Liste1"]["value"]) == ("75", "Deux")
    assert api.fill(by["Deroulante1"], "Marseille")[0] == 200  # free text: « Saisie libre permise »
    api.ok("props", page=0, xref=api.field("Deroulante1")["xref"], props={"editable": False})
    by = {x["name"]: x for x in api.overlay_fields()}
    assert api.fill(by["Deroulante1"], "Nice")[1]["error"] == "invalid_value"


def test_a_default_not_among_the_new_choices_goes_back_to_none(api):
    _open(f.other_software_form())
    pays = api.field("pays")
    reply = api.ok("props", page=0, xref=pays["xref"], props={"choices": pays["props"]["choices"][1:]})
    assert reply["field"]["props"]["default"] == ""
    assert next(x for x in api.overlay_fields() if x["name"] == "pays")["value"] == "BE"  # the value stays


# B04: renaming, moving up or down a choice loses neither the default choice, nor the value
# filled, nor the distinct export value of another choice (points 12 and 17).
def _choice_case(api, kind):
    _open(f.no_field_pdf())
    made = api.ok("create", page=0, kind=kind, rect=[72, 100, 222, 160])["field"]
    plain = [{"label": t, "export": t} for t in ("Un", "Deux", "Trois")]
    api.ok("props", page=0, xref=made["xref"],
           props={"choices": plain + [{"label": "Quatre", "export": "4"}], "default": "Deux"})
    by = {x["name"]: x for x in api.overlay_fields()}
    if api.fill(by[made["name"]], "Trois")[0] != 200:
        raise RuntimeError("precondition: the value Trois is filled")
    return made


@pytest.mark.parametrize("kind", ["combobox", "listbox"])
@pytest.mark.parametrize("gesture", ["rename_default", "rename_filled", "up", "down"])
def test_a_choice_renamed_or_moved_keeps_the_default_the_value_and_the_other_exports(api, tmp_path, kind, gesture):
    made = _choice_case(api, kind)
    choices = api.field(made["name"])["props"]["choices"]
    expected_default, expected_value = "Deux", "Trois"
    if gesture == "rename_default":
        choices[1] = {"label": "Deux bis", "export": "Deux bis"}
        expected_default = "Deux bis"
    elif gesture == "rename_filled":
        choices[2] = {"label": "Trois bis", "export": "Trois bis"}
        expected_value = "Trois bis"
    elif gesture == "up":
        choices[1], choices[2] = choices[2], choices[1]
    else:
        choices[2], choices[3] = choices[3], choices[2]
    api.ok("props", page=0, xref=made["xref"], props={"choices": choices})
    _reopen(tmp_path, api)
    props = api.field(made["name"])["props"]
    value = next(x for x in api.overlay_fields() if x["name"] == made["name"])["value"]
    value = value[0] if isinstance(value, list) and len(value) == 1 else value
    assert (props["default"], value) == (expected_default, expected_value), (gesture, props, value)
    assert {"label": "Quatre", "export": "4"} in props["choices"], props["choices"]


def test_the_default_choice_of_the_pdf_renamed_keeps_its_export_value(api):
    _open(f.other_software_form())
    pays = api.field("pays")
    choices = pays["props"]["choices"]
    choices[0] = {"label": "Francee", "export": choices[0]["export"]}  # as the panel renames it
    reply = api.ok("props", page=0, xref=pays["xref"], props={"choices": choices})
    p = reply["field"]["props"]
    assert p["default"] == "FR" and p["choices"][0] == {"label": "Francee", "export": "FR"}
    assert next(x for x in api.overlay_fields() if x["name"] == "pays")["value"] == "BE"


def test_a_property_sent_unchanged_writes_nothing(api):
    _open(f.other_software_form())
    nom = api.field("client.nom")
    before = _undo_names()
    reply = api.ok("props", page=0, xref=nom["xref"], props={**nom["props"], "name": "nom"})
    assert _undo_names() == before and reply["field"]["name"] == "client.nom"
    prenom = api.field("client.prenom")  # Times, read from /TiRo, sent back as read
    reply = api.ok("props", page=0, xref=prenom["xref"], props={"font": prenom["props"]["font"]})
    assert _undo_names() == before


def test_export_of_a_check_box_of_the_pdf_renamed_keeps_it_ticked(api, tmp_path):
    _open(f.other_software_form())
    accord = api.field("accord")
    reply = api.ok("props", page=0, xref=accord["xref"], props={"export": "Accepte"})
    assert reply["field"]["props"]["export"] == "Accepte"
    _reopen(tmp_path, api)
    entry = next(x for x in api.overlay_fields() if x["name"] == "accord")
    assert (entry["on_state"], entry["value"]) == ("Accepte", True)
    assert api.fill(entry, False)[0] == 200
    assert next(x for x in api.overlay_fields() if x["name"] == "accord")["value"] is False


def test_a_radio_button_of_the_pdf_moved_to_a_new_group_leaves_the_others_their_value(api, tmp_path):
    _open(f.other_software_form())
    civ = [x for x in api.fields()["fields"] if x["name"] == "civilite"]
    reply = api.ok("props", page=0, xref=civ[1]["xref"], props={"group": ""})  # « Mme », the one on
    assert reply["field"]["group"] == "Radio1" and reply["field"]["props"]["export"] == "Mme"
    _reopen(tmp_path, api)
    radios = [(x["name"], x["on_state"], x["value"]) for x in api.overlay_fields() if x["kind"] == "radio"]
    assert sorted(radios) == [("Radio1", "Mme", True), ("civilite", "Autre", False), ("civilite", "M", False)]

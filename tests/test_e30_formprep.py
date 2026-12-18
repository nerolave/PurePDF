"""Step 30, lot B: the engine and routes of the comfort of « Préparer » (recette 30, points 6 to 17, B06).

Through the real routes (``make_server``, the launch token, JSON bodies) and the
real history (``/api/document/undo`` and ``redo``), on the forms of
``fixtures/e29_pdfs.py`` and ``fixtures/e30_pdfs.py``; a file saved is read back
by PyMuPDF from disk. A precondition of a test raises RuntimeError, never
AssertionError.
"""

from __future__ import annotations

import base64

import pymupdf
import pytest

from app.engine import document, formprep, overlay
from fixtures import e29_pdfs as f29
from fixtures import e30_pdfs as f30
from test_e29_formprep import Api, _open, _saved, _undo_names, _widget


@pytest.fixture
def api(make_server):
    return Api(make_server())


def _state() -> tuple:
    """What a refusal must leave as it was: the history, the revision, the bytes (when
    two snapshots in a row are the same: an encrypted file is written anew each time)."""
    data = document._snapshot(document._s.doc)
    same = data == document._snapshot(document._s.doc)
    return _undo_names(), document.info()["revision"], data if same else None


def _undo(api) -> None:
    status, reply = api.call("/api/document/undo", {})
    if status != 200:
        raise RuntimeError(f"undo: {status} {reply}")


def _redo(api) -> None:
    status, reply = api.call("/api/document/redo", {})
    if status != 200:
        raise RuntimeError(f"redo: {status} {reply}")


def _reopen(tmp_path, name: str = "rouvert.pdf") -> pymupdf.Document:
    """Save, open the file written from disk as « Ouvrir » does, and return it read by PyMuPDF."""
    target = tmp_path / name
    document.save(str(target))
    document.open_path(str(target), discard=True)
    return pymupdf.open(target)


def _names(api, page: int | None = None) -> list[str]:
    return [x["name"] for x in api.fields()["fields"] if page is None or x["page"] == page]


def _texts(api, n: int, page: int = 0, x: float = 72, y: float = 100, w: float = 150, h: float = 22,
           dy: float = 40) -> list[dict]:
    """``n`` text fields created one under the other; their Fields."""
    return [api.ok("create", page=page, kind="text", rect=[x, y + dy * i, x + w, y + dy * i + h])["field"]
            for i in range(n)]


def _png_data_url(w: int = 60, h: int = 20) -> str:
    # a transparent background with one stroke, as the pad of « Signer » draws it
    samples = bytearray(w * h * 4)
    for y in range(h // 2 - 2, h // 2 + 2):
        for x in range(5, w - 5):
            samples[(y * w + x) * 4:(y * w + x) * 4 + 4] = bytes((20, 20, 120, 255))
    pix = pymupdf.Pixmap(pymupdf.csRGB, w, h, bytes(samples), True)
    return "data:image/png;base64," + base64.b64encode(pix.tobytes("png")).decode()


# ---- Field: tab (point 16) ------------------------------------------------------------------

def test_each_field_carries_its_rank_of_tabulation_as_remplir_numbers_it(api):
    _open(f29.other_software_form())
    prep = api.fields()["fields"]
    assert all("tab" in x for x in prep), prep[0]
    fill = {x["xref"]: x["tab"] for x in api.overlay_fields()}
    for page in {x["page"] for x in prep}:
        on_page = [x for x in prep if x["page"] == page]
        assert sorted(x["tab"] for x in on_page) == list(range(len(on_page)))
        filled = [x for x in on_page if x["xref"] in fill]
        assert [x["xref"] for x in sorted(filled, key=lambda x: x["tab"])] == \
            [x for x, _t in sorted(((x["xref"], fill[x["xref"]]) for x in filled), key=lambda t: t[1])]


# ---- create: Date, Signature, name, multiline (points 3, 6 to 8) ----------------------------

def test_date_and_signature_created_named_kept_after_reopening(api, tmp_path):
    _open(f29.no_field_pdf())
    date = api.ok("create", page=0, kind="date", rect=[72, 100, 162, 122])
    assert date["undo_label"] == "Créer le champ Date1"
    d = date["field"]
    assert (d["name"], d["kind"], d["limited"]) == ("Date1", "text", False)
    assert d["props"]["format"] == {"type": "date"}
    sig = api.ok("create", page=0, kind="signature", rect=[72, 200, 252, 250])
    assert sig["undo_label"] == "Créer le champ Signature1"
    s = sig["field"]
    assert (s["name"], s["kind"], s["limited"]) == ("Signature1", "signature", False)
    assert set(s["props"]) == {"tooltip", "border_color", "border_width", "fill_color"}
    assert api.ok("create", page=0, kind="date", rect=[72, 300, 162, 322])["field"]["name"] == "Date2"
    assert api.ok("create", page=0, kind="signature", rect=[300, 200, 480, 250])["field"]["name"] == "Signature2"
    others = [o for o in api.call("/api/overlay/fields")[1]["others"] if o["kind"] == "signature"]
    assert [(o["name"], o["signed"]) for o in others] == [("Signature1", False), ("Signature2", False)]
    doc = _reopen(tmp_path)
    w = _widget(doc, "Date1")
    assert (w.script_format, w.script_stroke) == ('AFDate_FormatEx("dd/mm/yyyy");', 'AFDate_KeystrokeEx("dd/mm/yyyy");')
    s = _widget(doc, "Signature1")
    assert s.field_type == pymupdf.PDF_WIDGET_TYPE_SIGNATURE and not s.is_signed
    assert doc.xref_get_key(s.xref, "V")[0] == "null"
    fields = doc.xref_get_key(doc.pdf_catalog(), "AcroForm/Fields")[1]
    parent = doc.xref_get_key(s.xref, "Parent")
    top = int(parent[1].split()[0]) if parent[0] == "xref" else s.xref
    assert f"{top} 0 R" in fields
    ap = doc.xref_stream(int(doc.xref_get_key(s.xref, "AP/N")[1].split()[0]))
    assert b"re S" in ap and b"Tj" not in ap and b"TJ" not in ap  # a frame, not MuPDF's « SIGN » tab
    listed = {x["name"]: x for x in api.fields()["fields"]}
    assert listed["Signature1"]["limited"] is False and listed["Date1"]["props"]["format"] == {"type": "date"}


def test_a_signature_created_takes_a_signature_placed_then_stays_untouched(api):
    _open(f29.no_field_pdf())
    s = api.ok("create", page=0, kind="signature", rect=[72, 200, 252, 250])["field"]
    status, reply = api.call("/api/overlay/signature-drawing",
                             {"page": 0, "rect": [80, 205, 240, 245], "png": _png_data_url()})
    assert status == 200, reply
    others = [o for o in api.call("/api/overlay/fields")[1]["others"] if o["kind"] == "signature"]
    assert [(o["xref"], o["signed"]) for o in others] == [(s["xref"], True)]
    signed = api.field("Signature1")
    assert signed["limited"] is True and signed["props"] == {}
    before = _state()
    status, reply = api.write("props", page=0, xref=s["xref"], props={"tooltip": "x"})
    assert (status, reply["error"]) == (409, "formprep_limited")
    assert _state() == before


def test_create_takes_a_name_cleaned_numbered_and_multiline(api):
    _open(f29.no_field_pdf())
    first = api.ok("create", page=0, kind="text", rect=[72, 100, 222, 122], name="Nom :  ")
    assert (first["field"]["name"], first["undo_label"]) == ("Nom", "Créer le champ Nom")
    assert api.ok("create", page=0, kind="text", rect=[72, 140, 222, 162], name="Nom.")["field"]["name"] == "Nom2"
    assert api.ok("create", page=0, kind="text", rect=[72, 180, 222, 202], name="Nom")["field"]["name"] == "Nom3"
    assert api.ok("create", page=0, kind="text", rect=[72, 220, 222, 242], name="")["field"]["name"] == "Texte1"
    long = api.ok("create", page=0, kind="checkbox", rect=[72, 260, 86, 274], name="x" * 60 + " :")
    assert long["field"]["name"] == "x" * 40
    multi = api.ok("create", page=0, kind="text", rect=[72, 300, 272, 360], multiline=True)["field"]
    assert multi["props"]["multiline"] is True
    before = _state()
    for body in ({"kind": "checkbox", "multiline": True}, {"kind": "text", "multiline": "oui"},
                 {"kind": "text", "name": 12}):
        status, reply = api.write("create", page=0, rect=[300, 300, 450, 322], **body)
        assert (status, reply["error"]) == (400, "invalid_input"), (body, reply)
    assert _state() == before


def test_create_many_is_one_step_and_a_bad_item_refuses_all(api):
    _open(f29.no_field_pdf())
    items = [{"kind": "text", "rect": [72, 100, 222, 122], "name": "Nom :"},
             {"kind": "checkbox", "rect": [72, 140, 84, 152], "name": "Accord"},
             {"kind": "text", "rect": [72, 180, 322, 240], "name": "", "multiline": True}]
    reply = api.ok("create-many", page=0, items=items)
    assert reply["undo_label"] == "Créer 3 champs"
    assert [x["name"] for x in reply["fields"]] == ["Nom", "Accord", "Texte1"]
    assert [x["kind"] for x in reply["fields"]] == ["text", "checkbox", "text"]
    assert reply["fields"][2]["props"]["multiline"] is True
    assert len(document._s.undo) == 1
    _undo(api)
    assert _names(api) == []
    _redo(api)
    assert _names(api) == ["Nom", "Accord", "Texte1"]
    before = _state()
    bad = items[:1] + [{"kind": "text", "rect": [10, 10, 12, 12]}]
    status, reply = api.write("create-many", page=0, items=bad)
    assert (status, reply["error"]) == (400, "formprep_too_small")
    status, reply = api.write("create-many", page=0, items=[])
    assert (status, reply["error"]) == (400, "invalid_input")
    assert _state() == before


# ---- formats (points 9 and 10) ----------------------------------------------------------------

@pytest.mark.parametrize("fmt, scripts", [
    ({"type": "number", "decimals": 2},
     ('AFNumber_Format(2, 2, 0, 0, "", true);', 'AFNumber_Keystroke(2, 2, 0, 0, "", true);')),
    ({"type": "number", "decimals": 0},
     ('AFNumber_Format(0, 2, 0, 0, "", true);', 'AFNumber_Keystroke(0, 2, 0, 0, "", true);')),
    ({"type": "date"}, ('AFDate_FormatEx("dd/mm/yyyy");', 'AFDate_KeystrokeEx("dd/mm/yyyy");')),
    ({"type": "zip"}, ("AFSpecial_Format(0);", "AFSpecial_Keystroke(0);")),
])
def test_a_format_is_written_as_the_standard_actions_and_read_back(api, tmp_path, fmt, scripts):
    _open(f29.no_field_pdf())
    field = _texts(api, 1)[0]
    reply = api.ok("props", page=0, xref=field["xref"], props={"format": fmt})
    assert reply["field"]["props"]["format"] == fmt
    assert reply["undo_label"] == "Modifier le champ Texte1"
    doc = _reopen(tmp_path)
    w = _widget(doc, "Texte1")
    assert (w.script_format, w.script_stroke) == scripts
    assert api.field("Texte1")["props"]["format"] == fmt
    api.ok("props", page=0, xref=api.field("Texte1")["xref"], props={"format": {"type": "none"}})
    doc = _reopen(tmp_path, "sans.pdf")
    w = _widget(doc, "Texte1")
    assert (w.script_format, w.script_stroke) == (None, None)
    assert api.field("Texte1")["props"]["format"] == {"type": "none"}


def test_formats_of_a_pdf_are_read_and_another_script_stays_intact(api, tmp_path):
    _open(f30.format_fields())
    fmt = {x["name"]: x["props"]["format"] for x in api.fields()["fields"]}
    assert fmt == {"montant": {"type": "number", "decimals": 2}, "prix": {"type": "number", "decimals": 2},
                   "naissance": {"type": "date"}, "code_postal": {"type": "zip"},
                   "majuscules": {"type": "none"}}
    other = api.field("majuscules")
    api.ok("props", page=0, xref=other["xref"], props={"tooltip": "En capitales", "format": {"type": "none"}})
    doc = _reopen(tmp_path)
    xref = _widget(doc, "majuscules").xref
    parent = int(doc.xref_get_key(xref, "Parent")[1].split()[0])
    action = int(doc.xref_get_key(parent, "AA/F")[1].split()[0])
    kind, js = doc.xref_get_key(action, "JS")
    js = doc.xref_stream(int(js.split()[0])).decode() if kind == "xref" else js
    assert "toUpperCase" in js


def test_a_bad_format_is_refused_and_writes_nothing(api):
    _open(f29.no_field_pdf())
    field = _texts(api, 1)[0]
    before = _state()
    for fmt, code in (({"type": "number", "decimals": 5}, "formprep_bounds"),
                      ({"type": "number"}, "invalid_input"),
                      ({"type": "money"}, "invalid_input"),
                      ("date", "invalid_input")):
        status, reply = api.write("props", page=0, xref=field["xref"], props={"format": fmt})
        assert reply["error"] == code, (fmt, reply)
        # B04: nothing written, neither the revision, the history, the bytes nor the field
        assert _state() == before, fmt
        assert api.field("Texte1")["props"]["format"] == {"type": "none"}, fmt
    check = api.ok("create", page=0, kind="checkbox", rect=[300, 100, 314, 114])["field"]
    before = _state()
    status, reply = api.write("props", page=0, xref=check["xref"], props={"format": {"type": "date"}})
    assert (status, reply["error"]) == (400, "invalid_input")
    assert _state() == before


def test_remplir_lists_the_format_of_each_field(api):
    _open(f30.format_fields())
    fields = {x["name"]: x for x in api.overlay_fields()}
    assert fields["montant"]["format"] == {"type": "number", "decimals": 2, "pattern": None}
    assert fields["prix"]["format"] == {"type": "number", "decimals": 2, "pattern": None}
    assert fields["naissance"]["format"] == {"type": "date", "decimals": None, "pattern": "dd/mm/yyyy"}
    assert fields["code_postal"]["format"] == {"type": "zip", "decimals": None, "pattern": None}
    assert "format" not in fields["majuscules"]


@pytest.mark.parametrize("name, typed, written", [
    ("prix", "1234,5", "1 234,50"),
    ("prix", "1 234,567", "1 234,57"),
    ("prix", "1.234,5", "1 234,50"),
    ("prix", "-12", "-12,00"),
    # B13: in the style 1 234,50 a point alone is the decimal comma
    ("prix", "1.5", "1,50"), ("prix", "1 234.567", "1 234,57"),
    ("montant", "1234.5", "1,234.50"),
    ("montant", "1,500", "1,500.00"),
    ("montant", "1,234.75", "1,234.75"),
    ("montant", "1 234 567", "1,234,567.00"),
    ("naissance", "5/3/2026", "05/03/2026"),
    ("naissance", "29/02/2024", "29/02/2024"),
    ("code_postal", "75001", "75001"),
    ("prix", "", ""),
])
def test_remplir_writes_a_value_in_the_form_of_its_format(api, tmp_path, name, typed, written):
    _open(f30.format_fields())
    field = next(x for x in api.overlay_fields() if x["name"] == name)
    assert field["format"]["type"] in ("number", "date", "zip")
    status, reply = api.fill(field, typed)
    assert status == 200, reply
    assert next(x for x in api.overlay_fields() if x["name"] == name)["value"] == written
    doc = _reopen(tmp_path)
    assert (_widget(doc, name).field_value or "") == written


@pytest.mark.parametrize("name, typed", [
    ("prix", "12a"), ("prix", "1,2,3"), ("prix", "12 34"), ("naissance", "31/02/2026"),
    # B06: a mark the style splits thousands by is never guessed as the decimal mark
    # (B13: in the style 1 234,50 a point splits thousands only with a comma or in several groups)
    ("prix", "1,234.5"), ("prix", "1.234.567.5"), ("montant", "1234,5"), ("montant", "1,5"),
    ("naissance", "2026-03-05"), ("code_postal", "7500"), ("code_postal", "750011"),
])
def test_remplir_refuses_a_value_that_breaks_the_format_and_keeps_the_former(api, name, typed):
    _open(f30.format_fields())
    field = next(x for x in api.overlay_fields() if x["name"] == name)
    good = {"prix": "10", "montant": "10", "naissance": "01/01/2000", "code_postal": "75001"}[name]
    if api.fill(field, good)[0] != 200:
        raise RuntimeError("the value of reference was refused")
    kept = next(x for x in api.overlay_fields() if x["name"] == name)["value"]
    before = _state()
    status, reply = api.fill(field, typed)
    assert (status, reply["error"]) == (400, "field_format"), reply
    assert (reply["format"], reply["decimals"], reply["pattern"]) == \
        (field["format"]["type"], field["format"]["decimals"], field["format"]["pattern"])
    assert _state() == before
    assert next(x for x in api.overlay_fields() if x["name"] == name)["value"] == kept


def test_a_date_field_created_accepts_a_date_typed(api, tmp_path):
    _open(f29.no_field_pdf())
    api.ok("create", page=0, kind="date", rect=[72, 100, 162, 122])
    field = next(x for x in api.overlay_fields() if x["name"] == "Date1")
    assert field["format"]["pattern"] == "dd/mm/yyyy"
    assert api.fill(field, "31/12/2026")[0] == 200
    assert api.fill(field, "32/12/2026")[1]["error"] == "field_format"
    doc = _reopen(tmp_path)
    assert _widget(doc, "Date1").field_value == "31/12/2026"


# ---- signature properties (point 6) -------------------------------------------------------------

def test_an_empty_signature_takes_tooltip_border_fill_and_name(api, tmp_path):
    _open(f29.no_field_pdf())
    s = api.ok("create", page=0, kind="signature", rect=[72, 200, 252, 250])["field"]
    reply = api.ok("props", page=0, xref=s["xref"],
                   props={"tooltip": "Signez ici", "border_color": "#0000ff", "border_width": 2,
                          "fill_color": "#eeeeff", "name": "Signature_client"})
    p = reply["field"]["props"]
    assert (p["tooltip"], p["border_color"], p["border_width"], p["fill_color"]) == \
        ("Signez ici", "#0000ff", 2, "#eeeeff")
    assert reply["field"]["name"] == "Signature_client"
    status, reply = api.write("props", page=0, xref=s["xref"], props={"font": "Times"})
    assert (status, reply["error"]) == (400, "invalid_input")
    doc = _reopen(tmp_path)
    w = _widget(doc, "Signature_client")
    assert w.field_type == pymupdf.PDF_WIDGET_TYPE_SIGNATURE and not w.is_signed
    ap = doc.xref_stream(int(doc.xref_get_key(w.xref, "AP/N")[1].split()[0]))
    assert b"0 0 1 RG" in ap and b"2 w" in ap


def test_a_signature_with_a_value_stays_limited(api):
    _open(f29.no_field_pdf())
    s = api.ok("create", page=0, kind="signature", rect=[72, 200, 252, 250])["field"]
    doc = document._s.doc
    holder = doc.get_new_xref()
    doc.update_object(holder, "<</Type/Sig/Filter/Adobe.PPKLite/Contents<00>>>")
    field = doc.xref_get_key(s["xref"], "Parent")
    target = int(field[1].split()[0]) if field[0] == "xref" else s["xref"]
    doc.xref_set_key(target, "V", f"{holder} 0 R")
    listed = api.field("Signature1")
    assert listed["limited"] is True and listed["props"] == {}
    before = _state()
    for props in ({"tooltip": "x"}, {"name": "Autre"}):
        status, reply = api.write("props", page=0, xref=s["xref"], props=props)
        assert (status, reply["error"]) == (409, "formprep_limited")
    status, reply = api.write("duplicate", page=0, xrefs=[s["xref"]], delta=[0, 80])
    assert (status, reply["error"]) == (409, "formprep_limited")
    assert _state() == before


# ---- duplicate (point 11) ---------------------------------------------------------------------

def test_duplicate_copies_kind_size_props_default_never_the_value_filled(api, tmp_path):
    _open(f29.no_field_pdf())
    t = _texts(api, 1)[0]
    api.ok("props", page=0, xref=t["xref"], props={"tooltip": "Aide", "default": "Défaut", "maxlen": 30,
                                                     "fill_color": "#ffeecc", "size": 9, "font": "Courier",
                                                     "format": {"type": "number", "decimals": 1}})
    if api.fill(next(x for x in api.overlay_fields() if x["name"] == "Texte1"), "42")[0] != 200:
        raise RuntimeError("fill refused")
    reply = api.ok("duplicate", page=0, xrefs=[t["xref"]], delta=[200, 50])
    assert reply["undo_label"] == "Dupliquer le champ Texte1"
    (copy,) = reply["fields"]
    assert copy["name"] == "Texte2" and copy["kind"] == "text"
    assert copy["rect"] == pytest.approx([272, 150, 422, 172])
    original = api.field("Texte1")
    assert original["rect"] == pytest.approx(t["rect"])
    assert copy["props"] == original["props"]
    values = {x["name"]: x["value"] for x in api.overlay_fields()}
    assert values == {"Texte1": "42,0", "Texte2": "Défaut"}
    doc = _reopen(tmp_path)
    assert _widget(doc, "Texte2").script_format == 'AFNumber_Format(1, 2, 0, 0, "", true);'
    assert _widget(doc, "Texte2").field_value == "Défaut"


def test_duplicate_of_a_radio_joins_its_group_with_a_free_choice(api):
    _open(f29.other_software_form())
    civ = [x for x in api.fields()["fields"] if x["name"] == "civilite"]
    reply = api.ok("duplicate", page=0, xrefs=[civ[0]["xref"]], delta=[0, 30])
    (copy,) = reply["fields"]
    assert (copy["kind"], copy["name"], copy["group"]) == ("radio", "civilite", "civilite")
    assert copy["props"]["export"] == "Choix1"
    reply = api.ok("duplicate", page=0, xrefs=[copy["xref"]], delta=[0, 30])
    assert reply["fields"][0]["props"]["export"] == "Choix2"
    assert len([x for x in api.fields()["fields"] if x["name"] == "civilite"]) == 5


def test_duplicate_of_several_kinds_is_one_step_named_by_kind_and_the_block_stays_in_the_page(api):
    _open(f29.no_field_pdf())
    d = api.ok("create", page=0, kind="date", rect=[72, 760, 162, 782])["field"]
    s = api.ok("create", page=0, kind="signature", rect=[200, 760, 380, 810])["field"]
    c = api.ok("create", page=0, kind="checkbox", rect=[400, 760, 414, 774])["field"]
    api.ok("props", page=0, xref=c["xref"], props={"export": "Oui", "default_on": True})
    steps = len(document._s.undo)
    reply = api.ok("duplicate", page=0, xrefs=[d["xref"], s["xref"], c["xref"]], delta=[0, 100])
    assert reply["undo_label"] == "Dupliquer 3 champs" and len(document._s.undo) == steps + 1
    names = [x["name"] for x in reply["fields"]]
    assert names == ["Date2", "Signature2", "Case2"]
    assert reply["fields"][0]["props"]["format"] == {"type": "date"}
    # the block went down only as far as the page goes: 842 - 810 = 32 points
    assert [x["rect"][1] for x in reply["fields"]] == pytest.approx([792, 792, 792])
    assert [x["rect"][3] - x["rect"][1] for x in reply["fields"]] == pytest.approx([22, 50, 14])
    assert next(x for x in api.overlay_fields() if x["name"] == "Case2")["value"] is True
    _undo(api)
    assert _names(api) == ["Date1", "Signature1", "Case1"]


def test_duplicate_refuses_a_push_button_and_unknown_fields(api):
    _open(f29.other_software_form())
    button = api.field("imprimer")
    before = _state()
    status, reply = api.write("duplicate", page=2, xrefs=[button["xref"]], delta=[0, 30])
    assert (status, reply["error"]) == (409, "formprep_limited")
    status, reply = api.write("duplicate", page=0, xrefs=[99999], delta=[0, 30])
    assert (status, reply["error"]) == (404, "formprep_no_field")
    text = api.field("client.nom")["xref"]
    for body in ({"xrefs": [], "delta": [0, 1]}, {"xrefs": [text] * 2, "delta": [0, 1]},
                 {"xrefs": [text], "delta": [0]}, {"xrefs": [text], "delta": [0, "x"]}):
        status, reply = api.write("duplicate", page=0, **body)
        assert (status, reply["error"]) == (400, "invalid_input"), body
    assert _state() == before


# ---- copies (point 12) --------------------------------------------------------------------------

def test_copies_go_down_edge_to_edge_named_in_sequence_in_one_step(api):
    _open(f29.no_field_pdf())
    t = _texts(api, 1)[0]
    reply = api.ok("copies", page=0, xref=t["xref"], count=3, direction="down", step=22)
    assert reply["undo_label"] == "Créer 3 copies du champ Texte1"
    assert [x["name"] for x in reply["fields"]] == ["Texte2", "Texte3", "Texte4"]
    assert [x["rect"] for x in reply["fields"]] == [pytest.approx([72, 100 + 22 * k, 222, 122 + 22 * k])
                                                    for k in (1, 2, 3)]
    reply = api.ok("copies", page=0, xref=t["xref"], count=2, direction="right", step=160)
    assert [x["rect"][0] for x in reply["fields"]] == pytest.approx([232, 392])
    _undo(api)
    assert len(_names(api)) == 4


def test_copies_that_do_not_fit_are_refused_with_how_many_fit(api):
    _open(f29.no_field_pdf())
    t = api.ok("create", page=0, kind="text", rect=[72, 700, 222, 722])["field"]
    before = _state()
    status, reply = api.write("copies", page=0, xref=t["xref"], count=10, direction="down", step=40)
    assert (status, reply["error"], reply["fit"]) == (400, "formprep_copies_dont_fit", 3)
    status, reply = api.write("copies", page=0, xref=t["xref"], count=2, direction="right", step=400)
    assert (reply["error"], reply["fit"]) == ("formprep_copies_dont_fit", 0)
    for body, prop in (({"count": 0, "step": 22}, "count"), ({"count": 51, "step": 22}, "count"),
                       ({"count": 2, "step": 21}, "step"), ({"count": 2, "step": 1001}, "step")):
        status, reply = api.write("copies", page=0, xref=t["xref"], direction="down", **body)
        assert (status, reply["error"], reply["prop"]) == (400, "formprep_bounds", prop), reply
    assert reply["high"] == 1000 and reply["low"] == 22
    for body in ({"count": "3", "step": 22}, {"count": 2, "step": "x"}, {"count": 2, "step": 22, "direction": "up"}):
        status, reply = api.write("copies", page=0, xref=t["xref"], **{"direction": "down", **body})
        assert (status, reply["error"]) == (400, "invalid_input"), body
    assert _state() == before


def test_copies_follow_the_screen_on_a_turned_page(api):
    _open(f29.rotated_pages_pdf())
    for page in (1, 2, 3):
        doc = document._s.doc
        m = doc[page].rotation_matrix
        # a field 150 x 22 on screen at (100, 100)
        shown = pymupdf.Rect(100, 100, 250, 122)
        t = api.ok("create", page=page, kind="text", rect=list(shown * doc[page].derotation_matrix))["field"]
        reply = api.ok("copies", page=page, xref=t["xref"], count=2, direction="down", step=30)
        on_screen = [pymupdf.Rect(x["rect"]) * m for x in reply["fields"]]
        assert [(round(r.x0), round(r.y0), round(r.width), round(r.height)) for r in on_screen] == \
            [(100, 130, 150, 22), (100, 160, 150, 22)], page
        reply = api.ok("copies", page=page, xref=t["xref"], count=1, direction="right", step=200)
        r = pymupdf.Rect(reply["fields"][0]["rect"]) * m
        assert (round(r.x0), round(r.y0)) == (300, 100), page


# ---- move and delete several (point 14) -----------------------------------------------------------

def test_move_a_block_in_one_step_stopped_at_the_edge(api):
    _open(f29.no_field_pdf())
    a, b = _texts(api, 2)
    reply = api.ok("move", page=0, xrefs=[a["xref"], b["xref"]], delta=[-100, 10])
    assert reply["undo_label"] == "Déplacer 2 champs"
    assert [x["rect"] for x in reply["fields"]] == [pytest.approx([0, 110, 150, 132]),
                                                     pytest.approx([0, 150, 150, 172])]
    reply = api.ok("move", page=0, xrefs=[a["xref"]], delta=[5, 0])
    assert reply["undo_label"] == "Déplacer le champ Texte1"
    _undo(api)
    _undo(api)
    assert api.field("Texte1")["rect"] == pytest.approx(a["rect"])
    assert api.field("Texte2")["rect"] == pytest.approx(b["rect"])


def test_delete_several_in_one_step(api, tmp_path):
    _open(f29.no_field_pdf())
    a, b, c = _texts(api, 3)
    before = _state()
    status, reply = api.write("delete", page=0, xrefs=[a["xref"], 99999])
    assert (status, reply["error"]) == (404, "formprep_no_field")
    assert _state() == before
    reply = api.ok("delete", page=0, xrefs=[a["xref"], c["xref"]])
    assert reply["undo_label"] == "Supprimer 2 champs" and reply["field"] is None
    assert _names(api) == ["Texte2"]
    doc = _saved(tmp_path)
    assert [w.field_name for w in doc[0].widgets()] == ["Texte2"]
    _undo(api)
    assert _names(api) == ["Texte1", "Texte2", "Texte3"]


# ---- align and distribute (point 15) -----------------------------------------------------------------

def test_align_on_the_first_field_selected(api):
    _open(f29.no_field_pdf())
    a = api.ok("create", page=0, kind="text", rect=[100, 100, 200, 120])["field"]
    b = api.ok("create", page=0, kind="text", rect=[150, 200, 300, 230])["field"]
    c = api.ok("create", page=0, kind="checkbox", rect=[50, 300, 64, 314])["field"]
    xrefs = [b["xref"], a["xref"], c["xref"]]
    expect = {
        "left": [150, 150, 150], "right": [300, 300, 300], "center": [225, 225, 225],
        "top": [200, 200, 200], "bottom": [230, 230, 230], "middle": [215, 215, 215],
    }
    for how, want in expect.items():
        reply = api.ok("arrange", page=0, xrefs=xrefs, how=how)
        assert reply["undo_label"] == "Aligner 3 champs"
        rects = [x["rect"] for x in reply["fields"]]
        got = {"left": [r[0] for r in rects], "right": [r[2] for r in rects],
               "center": [(r[0] + r[2]) / 2 for r in rects], "top": [r[1] for r in rects],
               "bottom": [r[3] for r in rects], "middle": [(r[1] + r[3]) / 2 for r in rects]}[how]
        assert got == pytest.approx(want), how
        assert [(r[2] - r[0], r[3] - r[1]) for r in rects] == pytest.approx([(150, 30), (100, 20), (14, 14)])
        _undo(api)


def test_distribute_keeps_the_extremes_and_equal_spaces(api):
    _open(f29.no_field_pdf())
    a = api.ok("create", page=0, kind="text", rect=[50, 100, 100, 120])["field"]
    b = api.ok("create", page=0, kind="text", rect=[110, 300, 190, 320])["field"]
    c = api.ok("create", page=0, kind="text", rect=[400, 500, 450, 520])["field"]
    d = api.ok("create", page=0, kind="text", rect=[200, 600, 220, 620])["field"]
    reply = api.ok("arrange", page=0, xrefs=[c["xref"], a["xref"], d["xref"], b["xref"]], how="distribute_h")
    assert reply["undo_label"] == "Répartir 4 champs"
    r = {x["name"]: x["rect"] for x in reply["fields"]}
    assert r["Texte1"][0] == 50 and r["Texte3"][0] == 400  # the extremes stay
    order = sorted(r.values(), key=lambda x: x[0])
    gaps = [order[i + 1][0] - order[i][2] for i in range(3)]
    assert gaps == pytest.approx([(400 - 100 - 80 - 20) / 3] * 3, abs=0.01)
    assert [x[1] for x in order] == pytest.approx([100, 300, 600, 500])  # nothing moves up or down
    _undo(api)
    reply = api.ok("arrange", page=0, xrefs=[a["xref"], b["xref"], c["xref"], d["xref"]], how="distribute_v")
    order = sorted((x["rect"] for x in reply["fields"]), key=lambda x: x[1])
    gaps = [order[i + 1][1] - order[i][3] for i in range(3)]
    assert gaps == pytest.approx([(600 - 120 - 40) / 3] * 3, abs=0.01)
    before = _state()
    status, reply = api.write("arrange", page=0, xrefs=[a["xref"], b["xref"]], how="distribute_h")
    assert (status, reply["error"]) == (400, "formprep_distribute_few")
    for body in ({"xrefs": [a["xref"]], "how": "left"}, {"xrefs": [a["xref"], b["xref"]], "how": "diagonal"}):
        status, reply = api.write("arrange", page=0, **body)
        assert (status, reply["error"]) == (400, "invalid_input"), body
    assert _state() == before


def test_align_on_a_turned_page_means_the_screen_and_stays_in_the_page(api):
    _open(f29.rotated_pages_pdf())
    for page in (1, 2, 3):
        doc = document._s.doc
        m, back = doc[page].rotation_matrix, doc[page].derotation_matrix
        a = api.ok("create", page=page, kind="text", rect=list(pymupdf.Rect(100, 100, 200, 120) * back))["field"]
        b = api.ok("create", page=page, kind="text", rect=list(pymupdf.Rect(300, 200, 400, 220) * back))["field"]
        reply = api.ok("arrange", page=page, xrefs=[a["xref"], b["xref"]], how="left")
        shown = [pymupdf.Rect(x["rect"]) * m for x in reply["fields"]]
        assert [round(r.x0) for r in shown] == [100, 100] and [round(r.y0) for r in shown] == [100, 200], page
        reply = api.ok("arrange", page=page, xrefs=[a["xref"], b["xref"]], how="bottom")
        shown = [pymupdf.Rect(x["rect"]) * m for x in reply["fields"]]
        assert [round(r.y1) for r in shown] == [120, 120], page


# ---- order of tabulation (points 16 and 17) ----------------------------------------------------------

def test_tab_order_written_in_annots_followed_by_remplir_after_reopening(api, tmp_path):
    _open(f29.no_field_pdf())
    a, b, c = _texts(api, 3)
    api.ok("create", page=0, kind="signature", rect=[300, 100, 480, 150])
    doc = document._s.doc
    doc[0].add_text_annot((500, 500), "note")  # an annotation that is not a widget keeps its place
    s = api.field("Signature1")
    order = [c["xref"], s["xref"], a["xref"], b["xref"]]
    reply = api.ok("tab-order", page=0, order=order)
    assert reply["undo_label"] == "Changer l'ordre de tabulation"
    assert [x["xref"] for x in reply["fields"]] == order
    assert [x["tab"] for x in reply["fields"]] == [0, 1, 2, 3]
    fill = sorted(api.overlay_fields(), key=lambda x: x["tab"])
    assert [x["name"] for x in fill] == ["Texte3", "Texte1", "Texte2"]
    saved = _reopen(tmp_path)
    assert saved.xref_get_key(saved[0].xref, "Tabs")[0] == "null"
    kinds = [saved.xref_get_key(int(x.split()[0]), "Subtype")[1]
             for x in saved.xref_get_key(saved[0].xref, "Annots")[1].strip("[]").split(" 0 R") if x.strip()]
    assert kinds[-2:] == ["/Text", "/Popup"]
    assert [w.field_name for w in saved[0].widgets()] == ["Texte3", "Signature1", "Texte1", "Texte2"]
    fill = sorted(api.overlay_fields(), key=lambda x: x["tab"])
    assert [x["name"] for x in fill] == ["Texte3", "Texte1", "Texte2"]
    assert [x["name"] for x in sorted(api.fields()["fields"], key=lambda x: x["tab"])] == \
        ["Texte3", "Signature1", "Texte1", "Texte2"]


@pytest.mark.parametrize("tabs", ["R", "C"])
def test_tab_order_takes_tabs_away_from_a_page_that_had_it(api, tmp_path, tabs):
    # B02: a page of /Tabs /R or /C, whose order of Tab differs from /Annots and from the order chosen
    _open(f30.tabs_form(tabs))
    doc = document._s.doc
    if doc.xref_get_key(doc[0].xref, "Tabs") != ("name", "/" + tabs):
        raise RuntimeError("precondition: the page carries /Tabs")
    by_tabs = [x["name"] for x in sorted(api.overlay_fields(), key=lambda x: x["tab"])]
    wanted = ["bas_gauche", "haut_droite", "haut_gauche"]
    if by_tabs == wanted or [w.field_name for w in doc[0].widgets()] == wanted:
        raise RuntimeError(f"precondition: the order chosen differs from /Tabs and /Annots, read {by_tabs}")
    order = [api.field(n)["xref"] for n in wanted]
    api.ok("tab-order", page=0, order=order)
    assert [x["name"] for x in sorted(api.overlay_fields(), key=lambda x: x["tab"])] == wanted
    saved = _reopen(tmp_path)
    assert saved.xref_get_key(saved[0].xref, "Tabs")[0] == "null"
    assert [w.field_name for w in saved[0].widgets()] == wanted
    assert [x["name"] for x in sorted(api.overlay_fields(), key=lambda x: x["tab"])] == wanted


def test_tab_order_undo_redo_and_refusals(api):
    _open(f29.no_field_pdf())
    a, b = _texts(api, 2)
    api.ok("tab-order", page=0, order=[b["xref"], a["xref"]])
    _undo(api)
    assert [x["name"] for x in sorted(api.overlay_fields(), key=lambda x: x["tab"])] == ["Texte1", "Texte2"]
    _redo(api)
    assert [x["name"] for x in sorted(api.overlay_fields(), key=lambda x: x["tab"])] == ["Texte2", "Texte1"]
    before = _state()
    for order in ([a["xref"]], [a["xref"], a["xref"]], [a["xref"], 99999], [a["xref"], b["xref"], 5], "ab"):
        status, reply = api.write("tab-order", page=0, order=order)
        assert (status, reply["error"]) == (400, "formprep_bad_order"), order
    status, reply = api.write("tab-order", page=0)
    assert (status, reply["error"]) == (400, "invalid_input")
    assert _state() == before


def test_sort_by_position_rows_then_left_to_right_on_screen(api):
    _open(f29.rotated_pages_pdf())
    for page in (0, 1, 2, 3):
        back = document._s.doc[page].derotation_matrix
        shown = {"c": (300, 102, 400, 122), "a": (50, 100, 150, 120), "d": (50, 200, 150, 220),
                 "b": (180, 104, 280, 118)}
        made = {}
        for key in ("c", "d", "a", "b"):
            made[key] = api.ok("create", page=page, kind="text",
                               rect=list(pymupdf.Rect(shown[key]) * back), name=f"{key}{page}")["field"]
        reply = api.ok("tab-order", page=page, sort=True)
        assert [x["name"] for x in reply["fields"]] == [f"{k}{page}" for k in "abcd"], page
        assert reply["undo_label"] == "Changer l'ordre de tabulation"


# ---- B06 bounds, XFA and protection ---------------------------------------------------------------------

@pytest.mark.parametrize("props, prop, low, high, zero", [
    ({"size": 1}, "size", 2, 144, True), ({"size": 145}, "size", 2, 144, True),
    ({"border_width": 13}, "border_width", 0, 12, False), ({"border_width": -1}, "border_width", 0, 12, False),
    ({"maxlen": -1}, "maxlen", 1, 10000, True), ({"maxlen": 10001}, "maxlen", 1, 10000, True),
])
def test_a_value_out_of_bounds_is_refused_with_its_bounds(api, props, prop, low, high, zero):
    _open(f29.no_field_pdf())
    field = _texts(api, 1)[0]
    before = _state()
    status, reply = api.write("props", page=0, xref=field["xref"], props=props)
    assert (status, reply["error"]) == (400, "formprep_bounds"), reply
    assert (reply["prop"], reply["low"], reply["high"], reply["zero"]) == (prop, low, high, zero)
    status, reply = api.write("props", page=0, xref=field["xref"], props={prop: "grand"})
    assert (status, reply["error"]) == (400, "invalid_input")
    assert _state() == before


@pytest.mark.parametrize("data, reason", [(f29.xfa_form, "formprep_xfa"), (f29.protected_form, "formprep_protected")])
def test_xfa_and_protected_forms_refuse_every_new_gesture(api, data, reason):
    _open(data())
    field = api.fields()["fields"][0]
    x = field["xref"]
    before = _state()
    for op, body in (("create", {"kind": "date", "rect": [300, 300, 390, 322]}),
                     ("create", {"kind": "signature", "rect": [300, 300, 480, 350]}),
                     ("create-many", {"items": [{"kind": "text", "rect": [300, 300, 450, 322]}]}),
                     ("duplicate", {"xrefs": [x], "delta": [0, 40]}),
                     ("copies", {"xref": x, "count": 1, "direction": "down", "step": 30}),
                     ("move", {"xrefs": [x], "delta": [0, 10]}),
                     ("delete", {"xrefs": [x]}),
                     ("arrange", {"xrefs": [x, x], "how": "left"}),
                     ("tab-order", {"sort": True})):
        status, reply = api.write(op, page=0, **body)
        assert (status, reply["error"]) == (409, reason), (op, reply)
    assert _state() == before

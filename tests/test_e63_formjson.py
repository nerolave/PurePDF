"""Step 63: the engine of « Données du formulaire » (form values to JSON and back), without any page.

Recipe points proven here: 3 (content of the file: name of the PDF, date, champs with nom, type,
valeur, page numbered as in the document, choix), 4 (state shown, unsaved changes included; check
box true or false; signature signed or not, never its image), 5 (temporary file then replacement,
a missing folder refused), 6 (one undoable step, the PDF not saved), 7 (skips and their reasons),
8 (not JSON, no « champs », over 5 MB), 9 (round trip with accents, new lines and boxes), 10 (read
only skipped and named), 11 (PDF without form, no file written), 12 (protected PDF: import refused,
export allowed), 13 (a body that is not a JSON object gets the common French detail).
"""

from __future__ import annotations

import json
import os

import pytest

from app.engine import document, formjson, pages
from app.engine.document import DocumentError
from fixtures import e63_pdfs as f
from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401


def _open(data=None, name="formulaire.pdf"):
    document.open_bytes(data if data is not None else f.form_pdf(), name=name, discard=True)


def _shown() -> dict:
    with document.locked() as doc:
        return {c["nom"]: c for c in formjson.data_of(doc)["champs"]}


def _payload(champs) -> bytes:
    return json.dumps({"champs": champs}, ensure_ascii=False).encode("utf-8")


def _leftovers(folder) -> list:
    return sorted(n for n in os.listdir(folder) if n.startswith(".~"))


FILLED = [
    {"nom": "nom", "valeur": "Hélène Çà"},
    {"nom": "adresse", "valeur": "12 rue de l'Église\n75001 Paris « bis »"},
    {"nom": "accord", "valeur": True},
    {"nom": "reponse", "valeur": "Non"},
    {"nom": "ville", "valeur": "Lyon"},
    {"nom": "couleur", "valeur": "Bleu"},
]


# ---- export -------------------------------------------------------------------------------

def test_export_writes_every_type_with_its_page_and_choices(tmp_path):
    _open()
    target = tmp_path / "formulaire_donnees.json"
    out = formjson.export(str(target))
    assert out == {"path": str(target), "fields": 9}
    raw = target.read_bytes()
    data = json.loads(raw.decode("utf-8"))
    assert b"\n  " in raw  # indented
    assert data["pdf"] == "formulaire.pdf" and data["date"][:4].isdigit() and "T" in data["date"]
    champs = {c["nom"]: c for c in data["champs"]}
    assert [c["nom"] for c in data["champs"]] == ["nom", "adresse", "accord", "reponse", "ville", "fixe",
                                                 "couleur", "signature", "visa"]
    assert {k: c["type"] for k, c in champs.items()} == {
        "nom": "texte", "adresse": "texte", "accord": "case", "reponse": "bouton radio",
        "ville": "liste déroulante", "fixe": "texte", "couleur": "liste", "signature": "signature",
        "visa": "signature"}
    assert {k: c["page"] for k, c in champs.items()} == {
        "nom": 1, "adresse": 1, "accord": 1, "reponse": 1, "ville": 1, "fixe": 1, "couleur": 2,
        "signature": 2, "visa": 2}
    assert champs["reponse"]["choix"] == ["Oui", "Non"] and champs["reponse"]["valeur"] is None
    assert champs["ville"]["choix"] == ["Paris", "Lyon", "Marseille"]
    assert champs["couleur"]["choix"] == ["Rouge", "Vert", "Bleu"]
    assert "choix" not in champs["nom"] and "choix" not in champs["accord"]
    assert champs["accord"]["valeur"] is False
    assert champs["fixe"]["valeur"] == "Valeur fixe"
    # a signature field says signed or not, never an image
    assert champs["signature"]["valeur"] is True and champs["visa"]["valeur"] is False
    assert set(champs["signature"]) == {"nom", "type", "valeur", "page"}
    assert _leftovers(tmp_path) == []


def test_export_carries_the_unsaved_values_shown(tmp_path):
    _open()
    formjson.import_data(_payload(FILLED))
    assert document.info()["modified"] is True
    target = tmp_path / "f.json"
    formjson.export(str(target))
    champs = {c["nom"]: c for c in json.loads(target.read_text(encoding="utf-8"))["champs"]}
    assert champs["accord"]["valeur"] is True and champs["reponse"]["valeur"] == "Non"
    assert champs["nom"]["valeur"] == "Hélène Çà"


def test_export_goes_through_a_temporary_file_then_replaces(tmp_path, monkeypatch):
    _open()
    target = tmp_path / "f.json"
    target.write_text("ancien", encoding="utf-8")
    with pytest.raises(DocumentError) as e:
        formjson.export(str(target))
    assert e.value.code == "file_exists"
    seen = []
    real = document.replace_flushed

    def watch(tmp, dest):
        seen.append((os.path.basename(tmp), os.path.exists(tmp), open(dest, encoding="utf-8").read()))
        real(tmp, dest)

    monkeypatch.setattr(document, "replace_flushed", watch)
    formjson.export(str(target), overwrite=True)
    assert seen and seen[0][0].startswith(".~") and seen[0][1] and seen[0][2] == "ancien"
    assert json.loads(target.read_text(encoding="utf-8"))["pdf"] == "formulaire.pdf"
    # a failure while writing leaves the former file whole and no temporary file
    monkeypatch.setattr(document, "replace_flushed", lambda tmp, dest: (_ for _ in ()).throw(OSError("disk")))
    with pytest.raises(DocumentError) as e:
        formjson.export(str(target), overwrite=True)
    assert e.value.code == "write_failed"
    assert json.loads(target.read_text(encoding="utf-8"))["pdf"] == "formulaire.pdf"
    assert _leftovers(tmp_path) == []


def test_export_refuses_a_missing_folder_and_a_wrong_extension(tmp_path):
    _open()
    with pytest.raises(DocumentError) as e:
        formjson.export(str(tmp_path / "absent" / "f.json"))
    assert e.value.code == "folder_not_found"
    with pytest.raises(DocumentError) as e:
        formjson.export(str(tmp_path / "f.txt"))
    assert e.value.code == "wrong_extension"


def test_a_pdf_without_form_says_so_and_writes_nothing(tmp_path):
    _open(f.plain_pdf(), "texte.pdf")
    for call in (lambda: formjson.export(str(tmp_path / "t.json")),
                 lambda: formjson.import_data(_payload(FILLED))):
        with pytest.raises(DocumentError) as e:
            call()
        assert e.value.code == "formjson_no_form"
    assert os.listdir(tmp_path) == []
    assert formjson.summary() == {"fields": 0, "protected": False}
    assert document.info()["can_undo"] is False


# ---- import -------------------------------------------------------------------------------

def test_import_fills_in_one_undoable_step_without_saving(tmp_path):
    _open()
    before = _shown()
    out = formjson.import_data(_payload(FILLED))
    assert out["filled"] == 6 and out["skipped"] == []
    info = document.info()
    assert info["undo_label"] == formjson.LABEL and info["modified"] is True and info["path"] is None
    shown = _shown()
    assert shown["adresse"]["valeur"] == "12 rue de l'Église\n75001 Paris « bis »"
    assert shown["accord"]["valeur"] is True and shown["reponse"]["valeur"] == "Non"
    assert shown["ville"]["valeur"] == "Lyon" and shown["couleur"]["valeur"] == "Bleu"
    document.undo()
    assert _shown() == {k: {**v} for k, v in before.items()}
    assert document.info()["can_undo"] is False


def test_round_trip_on_the_emptied_pdf_gives_the_same_values(tmp_path):
    _open()
    formjson.import_data(_payload(FILLED))
    target = tmp_path / "f.json"
    formjson.export(str(target))
    exported = json.loads(target.read_text(encoding="utf-8"))["champs"]
    _open()  # the same PDF, emptied
    out = formjson.import_data(target.read_bytes())
    skipped = {s["nom"]: s["raison"] for s in out["skipped"]}
    assert set(skipped) == {"fixe", "signature", "visa"}
    assert "lecture seule" in skipped["fixe"]
    with document.locked() as doc:
        again = formjson.data_of(doc)["champs"]
    assert [{k: v for k, v in c.items()} for c in again] == exported


def test_skips_name_each_field_and_its_reason():
    _open()
    out = formjson.import_data(_payload([
        {"nom": "inconnu", "valeur": "x"},
        {"nom": "ville", "valeur": "Nantes"},
        {"nom": "reponse", "valeur": "Peut-être"},
        {"nom": "nom", "valeur": "x" * 21},
        {"nom": "accord", "valeur": "oui"},
        {"nom": "couleur", "type": "case", "valeur": True},
        {"nom": "fixe", "valeur": "changée"},
        {"nom": "adresse", "valeur": "Lyon"},
    ]))
    reasons = {s["nom"]: s["raison"] for s in out["skipped"]}
    assert out["filled"] == 1
    assert reasons == {
        "inconnu": "absent du document",
        "ville": "choix « Nantes » inexistant",
        "reponse": "choix « Peut-être » inexistant",
        "nom": "texte plus long que la limite du champ, 20 caractères au plus",
        "accord": "valeur d'un autre type que le champ",
        "couleur": "type « case » différent de celui du champ, « liste »",
        "fixe": "en lecture seule",
    }
    shown = _shown()
    assert shown["fixe"]["valeur"] == "Valeur fixe" and shown["ville"]["valeur"] == ""
    assert shown["adresse"]["valeur"] == "Lyon"


def test_nothing_accepted_leaves_the_history_untouched():
    _open()
    out = formjson.import_data(_payload([{"nom": "inconnu", "valeur": 1}]))
    assert out["filled"] == 0 and document.info()["can_undo"] is False


@pytest.mark.parametrize("data,code", [
    (b"pas du json {", "formjson_not_json"),
    (b"\xff\xfe\x00", "formjson_not_json"),
    (b'[{"nom": "nom"}]', "formjson_no_fields"),
    (b'{"pdf": "x.pdf"}', "formjson_no_fields"),
    (b'{"champs": {"nom": "x"}}', "formjson_no_fields"),
])
def test_a_file_that_is_not_form_json_is_refused_without_change(data, code):
    _open()
    with pytest.raises(DocumentError) as e:
        formjson.import_data(data)
    assert e.value.code == code
    assert document.info()["can_undo"] is False and document.info()["modified"] is False


def test_a_file_over_five_megabytes_is_refused(tmp_path):
    _open()
    big = _payload([{"nom": "nom", "valeur": "x"}]) + b" " * (formjson.MAX_FILE_BYTES)
    path = tmp_path / "gros.json"
    path.write_bytes(big)
    for call in (lambda: formjson.import_data(big), lambda: formjson.import_path(str(path))):
        with pytest.raises(DocumentError) as e:
            call()
        assert e.value.code == "formjson_too_big"
    assert document.info()["can_undo"] is False
    # just under the bound is read
    ok = tmp_path / "ok.json"
    ok.write_bytes(_payload([{"nom": "nom", "valeur": "x"}]))
    assert formjson.import_path(str(ok))["filled"] == 1


def test_a_protected_pdf_refuses_the_import_and_allows_the_export(tmp_path):
    _open(f.protected_form_pdf(), "protege.pdf")
    assert formjson.summary() == {"fields": 9, "protected": True}
    path = tmp_path / "d.json"
    path.write_bytes(_payload(FILLED))
    for call in (lambda: formjson.import_data(_payload(FILLED)), lambda: formjson.import_path(str(path))):
        with pytest.raises(DocumentError) as e:
            call()
        assert e.value.code == "formjson_protected"
    assert document.info()["can_undo"] is False
    out = formjson.export(str(tmp_path / "protege_donnees.json"))
    assert out["fields"] == 9


# ---- route ----------------------------------------------------------------------------------

@pytest.fixture
def client(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from app.server import create_app
    monkeypatch.setenv("EDITEUR_PDF_PREFERENCES", str(tmp_path / "preferences.json"))
    return TestClient(create_app(token="t63", port=8063), base_url="http://127.0.0.1:8063")


@pytest.mark.parametrize("path", ["/api/formjson/export", "/api/formjson/import-path"])
def test_a_body_that_is_not_an_object_gets_the_common_french_detail(client, path):
    _open()
    for body in ('["x"]', '{"path": "x.json",}'):
        r = client.post(path, content=body.encode(),
                        headers={"X-Editor-Token": "t63", "Content-Type": "application/json"})
        assert r.status_code == 422, r.text
        assert r.json() == {"error": "bad_request", "detail": "Cette action n'a pas abouti. Réessayez."}


def test_the_routes_export_and_import_by_file(client, tmp_path):
    _open()
    h = {"X-Editor-Token": "t63"}
    assert client.get("/api/formjson/summary", headers=h).json() == {"fields": 9, "protected": False}
    r = client.post("/api/formjson/import-file", headers=h,
                    files={"file": ("d.json", _payload(FILLED), "application/json")})
    assert r.status_code == 200, r.text
    assert r.json()["filled"] == 6 and r.json()["info"]["undo_label"] == formjson.LABEL
    target = tmp_path / "f.json"
    r = client.post("/api/formjson/export", headers=h, json={"path": str(target)})
    assert r.status_code == 200, r.text
    assert pages.same_file(r.json()["path"], str(target))


# ---- a check box field of several boxes (B01) --------------------------------------------

def _boxes_pdf(states=("Homme", "Femme")) -> bytes:
    """One check box field « sexe », a parent whose kids carry the export values ``states``."""
    import pymupdf

    doc = pymupdf.open()
    page = doc.new_page()
    for i in range(len(states)):
        w = pymupdf.Widget()
        w.field_type = pymupdf.PDF_WIDGET_TYPE_CHECKBOX
        w.field_name = "sexe"
        w.rect = pymupdf.Rect(50 + 70 * i, 60, 66 + 70 * i, 76)
        page.add_widget(w)
    widgets = list(page.widgets())
    parent = doc.get_new_xref()
    doc.update_object(parent, "<</FT/Btn/T(sexe)/V/Off/Kids[%s]>>"
                      % " ".join("%d 0 R" % w.xref for w in widgets))
    for w, state in zip(widgets, states):
        for key in ("AP/N", "AP/D"):
            kind, value = doc.xref_get_key(w.xref, key)
            if kind == "dict":
                doc.xref_set_key(w.xref, key, value.replace("/Yes", "/" + state))
        for key in ("T", "FT", "V"):
            doc.xref_set_key(w.xref, key, "null")
        doc.xref_set_key(w.xref, "Parent", "%d 0 R" % parent)
    doc.xref_set_key(doc.pdf_catalog(), "AcroForm/Fields", "[%d 0 R]" % parent)
    data = doc.tobytes()
    doc.close()
    return data


def _ticked() -> dict:
    with document.locked() as doc:
        fields = formjson._fields(doc)
    return {w["on_state"]: w["value"] for w in fields["sexe"]["widgets"]}


@pytest.mark.parametrize("states", [("Homme", "Femme"), ("A", "B", "C")])
def test_a_box_field_of_several_values_round_trips_as_a_choice(tmp_path, states):
    data = _boxes_pdf(states)
    _open(data)
    entry = _shown()["sexe"]
    assert entry["type"] == "case" and entry["valeur"] is None and entry["choix"] == list(states)
    last = states[-1]
    out = formjson.import_data(_payload([{"nom": "sexe", "type": "case", "valeur": last}]))
    assert out["filled"] == 1 and out["skipped"] == []
    assert _ticked() == {s: s == last for s in states}
    target = tmp_path / "sexe_donnees.json"
    formjson.export(str(target))
    exported = json.loads(target.read_text("utf-8"))["champs"][0]
    assert exported["valeur"] == last and exported["choix"] == list(states)

    _open(data)  # the same PDF emptied
    out = formjson.import_data(target.read_bytes())
    assert out["filled"] == 1 and out["skipped"] == []
    assert _ticked() == {s: s == last for s in states}
    # null unticks the box ticked
    formjson.import_data(_payload([{"nom": "sexe", "valeur": None}]))
    assert _ticked() == {s: False for s in states}


def test_a_box_field_of_several_values_skips_an_unknown_value_and_a_bare_true():
    _open(_boxes_pdf())
    out = formjson.import_data(_payload([{"nom": "sexe", "valeur": "Autre"}]))
    assert out["filled"] == 0
    assert out["skipped"] == [{"nom": "sexe", "raison": "choix « Autre » inexistant"}]
    out = formjson.import_data(_payload([{"nom": "sexe", "valeur": True}]))
    assert out["filled"] == 0 and out["skipped"][0]["raison"].startswith("case à plusieurs valeurs")
    out = formjson.import_data(_payload([{"nom": "sexe", "valeur": 3}]))
    assert out["skipped"] == [{"nom": "sexe", "raison": "valeur d'un autre type que le champ"}]
    assert _ticked() == {"Homme": False, "Femme": False}


def test_a_simple_box_repeated_on_two_widgets_stays_true_or_false():
    _open(_boxes_pdf(("Oui", "Oui")))
    entry = _shown()["sexe"]
    assert entry["valeur"] is False and "choix" not in entry
    out = formjson.import_data(_payload([{"nom": "sexe", "valeur": True}]))
    assert out["filled"] == 1 and out["skipped"] == []
    assert _shown()["sexe"]["valeur"] is True and "choix" not in _shown()["sexe"]
    out = formjson.import_data(_payload([{"nom": "sexe", "valeur": "Oui"}]))
    assert out["skipped"] == [{"nom": "sexe", "raison": "valeur d'un autre type que le champ"}]

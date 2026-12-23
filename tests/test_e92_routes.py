"""Step 92, the routes of /api/biffage: what they refuse, and what their replies and refusals say."""

from __future__ import annotations

import json
import logging

import pytest
from fastapi.testclient import TestClient

from app import partage_windows
from app.engine import document, index_biffage, partage
from app.server import create_app
from fixtures import e05_pdfs, e92_pdfs as pdfs
from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401 - autouse: never the real folder

pytestmark = pytest.mark.skipif(e05_pdfs.tessdata_dir() is None, reason="no tessdata")


@pytest.fixture(autouse=True)
def around(monkeypatch, tmp_path):
    monkeypatch.setenv("EDITEUR_PDF_TESSDATA", str(e05_pdfs.tessdata_dir()))
    monkeypatch.setattr(partage, "_base", lambda: str(tmp_path / "PurePDF-partage"))
    monkeypatch.setattr(partage, "_home", None)
    yield
    if partage._held:
        partage._held.close()


@pytest.fixture
def client():
    with TestClient(create_app(token="test-token-92", port=8765), base_url="http://127.0.0.1:8765",
                    headers={"X-Editor-Token": "test-token-92"}) as made:
        yield made


def _post(client, route, **body):
    return client.post("/api/biffage" + route, json=body)


@pytest.fixture
def opened(client, tmp_path):
    path = tmp_path / "Relevé Vernolle 14328.pdf"
    path.write_bytes(pdfs.statement())
    document.open_path(str(path))
    return path


def _found(client) -> dict:
    got = _post(client, "/chercher", revision=document._s.revision)
    assert got.status_code == 200, got.text
    return got.json()


def test_the_whole_way_and_nothing_in_the_journal(client, opened, tmp_path, caplog):
    caplog.set_level(logging.DEBUG)
    before = opened.read_bytes()
    found = _found(client)
    made = _post(client, "/index", name="Dossier Exemple")
    assert made.status_code == 200 and made.json()["indexes"][0]["name"] == "Dossier Exemple"
    rows = _post(client, "/choisir", work=found["work"], index=made.json()["id"]).json()["rows"]
    ticked = [r["id"] for r in rows if r["kind"] != "montant"]
    name = _post(client, "/nom", work=found["work"], rows=ticked).json()["name"]
    assert "ernolle" not in name and "14328" not in name
    out = tmp_path / "copie.pdf"
    report = _post(client, "/enregistrer", work=found["work"], rows=ticked, path=str(out))
    assert report.status_code == 200, report.text
    assert pdfs.left(out.read_bytes()) == []
    again = _post(client, "/enregistrer", work=found["work"], rows=ticked, path=str(out))
    assert again.json()["error"] == "file_exists"
    over = _post(client, "/enregistrer", work=found["work"], rows=ticked, path=str(opened), overwrite=True)
    assert over.json()["error"] == "is_current_document" and opened.read_bytes() == before
    outs = [r["out"] for r in rows if r.get("out")]
    said = caplog.text
    assert not [v for v in [*(r["value"] for r in rows if r.get("value")), *outs, "Dossier Exemple", "Vernolle"] if v in said]


def test_the_share_says_no_path_and_leaves_nothing_when_refused(client, opened, monkeypatch, tmp_path):
    monkeypatch.setattr(partage_windows, "share_ready", lambda: True)
    given = []
    monkeypatch.setattr(partage_windows, "copy_file", lambda path, *_: given.append(str(path)))
    found = _found(client)
    rows = _post(client, "/choisir", work=found["work"]).json()["rows"]
    ticked = [r["id"] for r in rows if r["kind"] != "montant"]
    got = _post(client, "/partager", work=found["work"], rows=ticked, action="copier")
    assert got.status_code == 200 and "path" not in got.json() and len(given) == 1
    with open(given[0], "rb") as handle:
        assert pdfs.left(handle.read()) == []
    for action in ("word", "excel", "ailleurs"):
        assert _post(client, "/partager", work=found["work"], rows=ticked, action=action).status_code == 422
    assert len(given) == 1


@pytest.mark.parametrize("path, body", [
    ("/chercher", {}), ("/chercher", {"revision": "1"}), ("/ajouter", {"work": "x", "value": 14328}),
    ("/remplacer", {"work": "x", "row": "0", "new": ["VERNOLLE"]}), ("/enregistrer", {"work": "x", "rows": "0", "path": "VERNOLLE"}),
    ("/index", {"name": "VERNOLLE", "secret": "VERNOLLE"}), ("/fermer", {"VERNOLLE": 1}),
])
def test_a_bad_body_is_refused_without_its_values(client, path, body):
    got = client.post("/api/biffage" + path, json=body)
    assert got.status_code == 422 and got.json()["error"] == "biffage_bad_request"
    assert "VERNOLLE" not in got.text and "14328" not in got.text


def test_the_refusals_never_say_a_value(client, opened):
    found = _found(client)
    work = found["work"]
    rows = _post(client, "/choisir", work=work).json()["rows"]
    name = next(r for r in rows if r["genre"] == "nom")
    account = next(r for r in rows if r["value"] == "14328")
    for path, body, code in (
        ("/ajouter", {"value": "Tartempion"}, "biffage_value_absent"),
        ("/remplacer", {"row": account["id"], "new": "12/03/1961"}, "biffage_replacement_is_real"),
        ("/remplacer", {"row": name["id"], "new": ""}, "biffage_bad_replacement"),
        ("/enregistrer", {"rows": [], "path": "C:/VERNOLLE.pdf"}, "biffage_nothing"),
    ):
        got = _post(client, path, work=work, **body)
        assert got.json()["error"] == code
        assert not [v for v in ("Tartempion", "1961", "VERNOLLE") if v in json.dumps(got.json())]
    assert _post(client, "/fermer").status_code == 200
    assert _post(client, "/choisir", work=work).json()["error"] == "biffage_gone"


def test_a_document_changed_since_is_refused(client, opened, tmp_path):
    assert _post(client, "/chercher", revision=document._s.revision + 7).json()["error"] == "stale_revision"


def test_the_indexes_and_their_password(client, opened):
    differ = _post(client, "/index", name="A", password="Mot de passe 92 !", confirmation="Mot de passe 93 !")
    assert differ.json()["error"] == "biffage_password_mismatch" and index_biffage.listed() == []
    made = _post(client, "/index", name="A", password="Mot de passe 92 !", confirmation="Mot de passe 92 !").json()
    work = _found(client)["work"]
    assert _post(client, "/choisir", work=work, index=made["id"]).json()["error"] == "biffage_index_locked"
    assert _post(client, "/choisir", work=work, index=made["id"], password="x" * 9).json()["error"] == "biffage_index_wrong_password"
    assert _post(client, "/choisir", work=work, index=made["id"], password="Mot de passe 92 !").status_code == 200
    assert _post(client, "/index/renommer", id=made["id"], name="B").json()["indexes"][0]["name"] == "B"
    for ident in ("../../options", "", "..\\x"):
        assert _post(client, "/index/supprimer", id=ident).json()["error"] == "biffage_index_missing"
    assert _post(client, "/index/supprimer", id=made["id"]).json()["indexes"] == []
    assert client.get("/api/biffage/index").json() == {"indexes": []}


def test_a_signed_document_is_told(client, opened, monkeypatch, tmp_path):
    monkeypatch.setattr(document._s, "signed", True)
    found = _found(client)
    assert found["signed"] is True
    rows = _post(client, "/choisir", work=found["work"]).json()["rows"]
    got = _post(client, "/enregistrer", work=found["work"], rows=[rows[0]["id"]], path=str(tmp_path / "b.pdf")).json()
    assert got["signature_lost"] is True

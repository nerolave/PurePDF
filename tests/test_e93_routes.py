"""Step 93, the routes of /api/retour: the whole way, what they refuse, and that no value, replacement
nor name of an index reaches the journal, a refusal or a file left behind."""

from __future__ import annotations

import json
import logging
import tempfile

import pytest
from fastapi.testclient import TestClient

from app.engine import document, index_biffage, partage
from app.server import create_app
from fixtures import e05_pdfs
from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401 - autouse: never the real folder
from test_e93_moteur import OTHER, chart, index_of, tight

pytestmark = pytest.mark.skipif(e05_pdfs.tessdata_dir() is None, reason="no tessdata")
SAID = ("14328", "100001", "ernolle", "Alvane", "Dossier Un")


@pytest.fixture(autouse=True)
def around(monkeypatch, tmp_path):
    monkeypatch.setenv("EDITEUR_PDF_TESSDATA", str(e05_pdfs.tessdata_dir()))
    monkeypatch.setattr(partage, "_base", lambda: str(tmp_path / "PurePDF-partage"))
    place = tmp_path / "temporaires"
    place.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(place))
    yield
    assert [p for p in place.iterdir()] == []


@pytest.fixture
def client():
    with TestClient(create_app(token="test-token-93", port=8765), base_url="http://127.0.0.1:8765",
                    headers={"X-Editor-Token": "test-token-93"}) as made:
        yield made


def _post(client, route, **body):
    return client.post("/api/retour" + route, json=body)


def test_the_document_all_the_way_through_the_child_processes(client, tmp_path, caplog):
    caplog.set_level(logging.DEBUG)
    ident = index_of("Dossier Un")
    kept = (index_biffage.folder() / f"{ident}.index").read_bytes()
    path = tmp_path / "Graphique biffé.pdf"
    path.write_bytes(chart("100001", "100002"))
    before = path.read_bytes()
    document.open_path(str(path))
    found = _post(client, "/lire", revision=document._s.revision).json()
    assert found["suggested"] == ident and found["pages"] == 1 and found["unread"] == []
    rows = _post(client, "/choisir", work=found["work"], index=ident).json()["rows"]
    assert _post(client, "/nom", work=found["work"]).json() == {"name": "Graphique (vraies valeurs).pdf"}
    out = tmp_path / "sortie" / "copie.pdf"
    out.parent.mkdir()
    sent = {"work": found["work"], "rows": [r["id"] for r in rows], "path": str(out)}
    report = _post(client, "/enregistrer", **sent)
    assert report.status_code == 200 and report.json()["replaced"] == 11 and report.json()["as_images"] == [0]
    assert tight(out.read_bytes()).count("14328") == 6
    assert _post(client, "/enregistrer", **sent).json()["error"] == "file_exists"
    assert _post(client, "/enregistrer", **{**sent, "path": str(path), "overwrite": True}).json()["error"] == "is_current_document"
    assert path.read_bytes() == before and (index_biffage.folder() / f"{ident}.index").read_bytes() == kept
    assert [p.name for p in out.parent.iterdir()] == ["copie.pdf"]
    assert _post(client, "/lire", revision=document._s.revision + 1).json()["error"] == "stale_revision"
    assert not [v for v in SAID if v in caplog.text]


def test_a_pasted_text_and_the_index_of_another_folder(client, caplog):
    caplog.set_level(logging.DEBUG)
    mine, other = index_of("Dossier Un"), index_of("Dossier Deux", OTHER[1], OTHER[0])
    work = _post(client, "/coller", text="Mme Alvane Modèle, compte 100001").json()
    assert work["suggested"] == mine
    assert _post(client, "/choisir", work=work["work"], index=other).json() == {"rows": [], "more": 0, "fit": "other", "better": mine}
    rows = _post(client, "/choisir", work=work["work"], index=mine).json()["rows"]
    got = _post(client, "/convertir", work=work["work"], rows=[r["id"] for r in rows]).json()
    assert got == {"text": "Mme Claire Vernolle, compte 14328", "replaced": 2}
    assert _post(client, "/fermer").json() == {}
    assert _post(client, "/convertir", work=work["work"], rows=["r1"]).json()["error"] == "biffage_gone"
    assert not [v for v in SAID if v in caplog.text]


def test_a_failure_of_the_child_says_nothing_of_the_page(client, tmp_path, monkeypatch, caplog):
    from app.engine import word

    def broken(*_args):
        raise word.ConversionFailed("ValueError: Alvane Modèle 100001")

    index_of("Dossier Un")
    path = tmp_path / "a.pdf"
    path.write_bytes(chart("100001", "100002"))
    document.open_path(str(path))
    monkeypatch.setattr(word, "run", broken)
    got = _post(client, "/lire", revision=document._s.revision)
    assert got.json()["error"] == "biffage_failed"
    assert not [v for v in SAID if v in got.text + caplog.text]


@pytest.mark.parametrize("path, body", [
    ("/lire", {}), ("/lire", {"revision": "VERNOLLE"}), ("/coller", {"text": 14328}), ("/coller", {"VERNOLLE": "14328"}),
    ("/choisir", {"work": "x", "index": ["VERNOLLE"]}), ("/convertir", {"work": "x", "rows": "VERNOLLE"}),
    ("/enregistrer", {"work": "x", "rows": [], "path": 14328}), ("/fermer", {"VERNOLLE": 1})])
def test_a_bad_body_is_refused_without_its_values(client, path, body):
    got = client.post("/api/retour" + path, json=body)
    assert got.status_code == 422 and got.json()["error"] == "biffage_bad_request"
    assert "VERNOLLE" not in got.text and "14328" not in got.text


def test_the_texts_refused(client):
    for text, code in (("", "retour_no_text"), (" \n", "retour_no_text"), ("a" * 300_001, "retour_long_text")):
        assert _post(client, "/coller", text=text).json()["error"] == code
    work = _post(client, "/coller", text="Alvane").json()["work"]
    for index in ("../../options", "", "0" * 16):
        got = _post(client, "/choisir", work=work, index=index).json()
        assert got["error"] == "biffage_index_missing" and "Alvane" not in json.dumps(got)


def test_no_route_answers_without_the_token():
    with TestClient(create_app(token="test-token-93", port=8765), base_url="http://127.0.0.1:8765") as bare:
        assert bare.post("/api/retour/coller", json={"text": "a"}).status_code in (401, 403)

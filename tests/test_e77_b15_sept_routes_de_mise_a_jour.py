"""Step 77, B15: the routes of the update that take no body accepted a body that is not UTF-8.

Defect (full proof of the pilot on 9cb2077, tests/test_e20_b35_un_corps_json_qui_n_est.py): POST
/api/mise-a-jour/auto, /rechercher, /plus-tard, /ignorer, /telecharger, /annuler and /rouvrir
answered 200 to a JSON body whose bytes are not UTF-8, and did their action.
Expected (recipe 20, point 10, and B20 of step 20): the coded refusal of every other route,
``{"error": ..., "detail": ...}``, which never quotes the body. An empty body and ``{}``, what the
page sends, are still accepted.
"""

from __future__ import annotations

import pytest

PASSWORD = "Illisib1e-MotDePasse"
BODY = ('{"password": "' + PASSWORD + '", "x": "').encode() + b"\xff\xfe" + b'"}'
ROUTES = ["/auto", "/rechercher", "/plus-tard", "/ignorer", "/telecharger", "/annuler", "/rouvrir"]


@pytest.fixture
def client(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from app.server import create_app
    monkeypatch.setenv("EDITEUR_PDF_PREFERENCES", str(tmp_path / "preferences.json"))
    monkeypatch.setenv("APPDATA", str(tmp_path))
    return TestClient(create_app(token="t77", port=8077), base_url="http://127.0.0.1:8077",
                      raise_server_exceptions=False)


@pytest.mark.parametrize("path", ROUTES)
def test_a_body_that_is_not_utf8_gets_a_coded_refusal(client, path):
    r = client.post("/api/mise-a-jour" + path, content=BODY,
                    headers={"X-Editor-Token": "t77", "Content-Type": "application/json"})
    assert r.status_code >= 400, (path, r.status_code, r.text[:200])
    assert PASSWORD not in r.text
    reply = r.json()
    assert isinstance(reply, dict) and isinstance(reply.get("error"), str), reply


@pytest.mark.parametrize("path", ROUTES)
@pytest.mark.parametrize("content", [b"", b"{}"])
def test_the_bodies_of_the_page_are_still_accepted(client, path, content):
    headers = {"X-Editor-Token": "t77"}
    if content:
        headers["Content-Type"] = "application/json"
    r = client.post("/api/mise-a-jour" + path, content=content, headers=headers)
    assert r.status_code == 200, (path, content, r.status_code, r.text[:200])

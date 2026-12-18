"""Step 20, closing security pass: a body that cannot be decoded gets the English, uncoded 400 of FastAPI.

Defect: on every route that reads its body through FastAPI (``Body(None)`` of cocher, ocr, overlay,
richtext, textedit, textlayer, and ``body_of`` of document and pages), a JSON body whose bytes are
not UTF-8 (``{"password": "...", "x": "<FF FE>"}``) is answered ``400 {"detail": "There was an error
parsing the body"}``: no code, in English. FastAPI raises it as an HTTPException, not as the
RequestValidationError the handler of ``app/server.py`` (B20) turns into a coded refusal.
Expected (recipe 20, point 10, and B20): every refusal of a forged body is a coded refusal
(``{"error": ..., "detail": ...}``) that never quotes the body, the generic ``bad_request`` with
its French detail when it is a 422 (the rule of the test of B20), as the routes of structure,
pages/insert and preferences already answer (a code their script translates).
"""

from __future__ import annotations

import importlib
import pkgutil

import pytest

PASSWORD = "Illisib1e-MotDePasse"
INVALID_REQUEST = "Cette action n'a pas abouti. Réessayez."
BODY = ('{"password": "' + PASSWORD + '", "path": "x.pdf", "x": "').encode() + b"\xff\xfe" + b'"}'


def _routes():
    import app.routes as package
    found = []
    for info in pkgutil.iter_modules(package.__path__):
        router = getattr(importlib.import_module(f"app.routes.{info.name}"), "router", None)
        for route in getattr(router, "routes", []):
            for method in sorted(getattr(route, "methods", None) or ()):
                if method in ("POST", "PUT"):
                    found.append((info.name, method, route.path.replace("{page}", "0")))
    return found


@pytest.fixture
def client(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from app.server import create_app
    monkeypatch.setenv("EDITEUR_PDF_PREFERENCES", str(tmp_path / "preferences.json"))
    return TestClient(create_app(token="t20i", port=8021), base_url="http://127.0.0.1:8021",
                      raise_server_exceptions=False)


def test_a_body_that_is_not_utf8_gets_a_coded_refusal(client):
    routes = _routes()
    if len(routes) <= 20 or not any(p == "/api/document/open-path" for _, _, p in routes):
        raise RuntimeError(f"precondition: the routes of app/routes were not found: {len(routes)}")
    # precondition: the same bytes are not UTF-8 (else the case would exercise nothing)
    try:
        BODY.decode("utf-8")
    except UnicodeDecodeError:
        pass
    else:
        raise RuntimeError("precondition: the forged body decodes as UTF-8")
    faults = []
    for module, method, path in routes:
        r = client.request(method, path, content=BODY,
                           headers={"X-Editor-Token": "t20i", "Content-Type": "application/json"})
        where = f"{module} {method} {path} -> {r.status_code} {r.text[:120]}"
        if r.status_code < 400:
            faults.append("accepted: " + where)
            continue
        if PASSWORD in r.text:
            faults.append("quotes the body: " + where)
        try:
            reply = r.json()
        except ValueError:
            faults.append("not JSON: " + where)
            continue
        if not isinstance(reply, dict) or not isinstance(reply.get("error"), str):
            faults.append("no code: " + where)
        elif reply["error"] == "bad_request" and r.status_code == 422 \
                and reply.get("detail") != INVALID_REQUEST:
            faults.append("bad_request without its French detail: " + where)
    assert not faults, f"{len(faults)} of {len(routes)} routes:\n" + "\n".join(faults)

"""Step 20, defect B20: the category test of B10 held only four modules to a coded refusal.

Defect: the modules of the routes outside document, pages, structure and textlayer (apropos,
cocher, ocr, overlay, preferences, richtext, textedit), and a JSON body that cannot be read at any
route (``{"path":"x.pdf","password":"P",}``), got the raw 422 reply of FastAPI: in English,
without a code, with an ``input`` field that copies what was sent.
Expected (recette 20, point 10): every validation error of every route is a coded refusal
(``{"error": ..., "detail": "..."}``), never quotes the body, and a refusal of the generic code
``bad_request`` carries a French detail (the page shows it after « Erreur inattendue : »).
"""

from __future__ import annotations

import importlib
import json
import pkgutil

import pytest

PASSWORD = "Ouv3rt-B20x"
INVALID_REQUEST = "Cette action n'a pas abouti. Réessayez."

# Raw bodies: forged to fail validation (wrong types, the password everywhere), and bodies that
# are not JSON at all (a trailing comma, a cut object, plain words).
_BODIES = [
    json.dumps({"password": PASSWORD}),
    json.dumps({k: [PASSWORD] for k in ("path", "password", "pages", "page", "points", "text", "all",
                                        "delta", "before", "overwrite", "discard", "dpi", "theme",
                                        "revision", "id", "x", "y", "rect", "image", "fields")}),
    json.dumps({k: {"x": PASSWORD} for k in ("path", "password", "page", "text", "theme")}),
    json.dumps([PASSWORD]),
    json.dumps(PASSWORD),
    '{"path":"x.pdf","password":"' + PASSWORD + '",}',
    '{"path":"x.pdf","password":"' + PASSWORD + '"',
    "password=" + PASSWORD,
]


def _routes():
    """(method, path) of every POST or PUT route of every module of app/routes."""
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
    return TestClient(create_app(token="t20", port=8020), base_url="http://127.0.0.1:8020")


def test_every_validation_refusal_of_every_route_is_coded(client):
    routes = _routes()
    modules = {m for m, _, _ in routes}
    # apropos has no POST route: its GET takes no body
    if not {"cocher", "ocr", "overlay", "preferences", "richtext", "textedit"} <= modules \
            or len(routes) <= 20:
        raise RuntimeError(f"precondition: the modules of app/routes were not all found: {modules}")
    faults = []
    for module, method, path in routes:
        for body in _BODIES:
            r = client.request(method, path, content=body.encode(),
                               headers={"X-Editor-Token": "t20", "Content-Type": "application/json"})
            if r.status_code < 400:
                continue
            where = f"{module} {method} {path} {body[:50]} -> {r.status_code} {r.text[:160]}"
            if PASSWORD in r.text:
                faults.append("quotes the body: " + where)
            try:
                reply = r.json()
            except ValueError:
                faults.append("not JSON: " + where)
                continue
            if not isinstance(reply, dict) or not isinstance(reply.get("error"), str) \
                    or not isinstance(reply.get("detail"), str) or "input" in reply:
                faults.append("not a coded refusal: " + where)
            elif reply["error"] == "bad_request" and r.status_code == 422 \
                    and reply["detail"] != INVALID_REQUEST:
                faults.append("generic refusal without its French detail: " + where)
    assert not faults, f"{len(faults)} faults:\n" + "\n".join(faults)


# A module whose script reads a code of its own for a bad body keeps it (textedit_bad_request,
# ...); the others get the generic code bad_request. The detail is French in both.
@pytest.mark.parametrize("path,code", [
    ("/api/document/open-path", "bad_request"), ("/api/pages/rotate", "bad_request"),
    ("/api/cocher/write", "bad_request"), ("/api/overlay/field", "bad_request"),
    ("/api/textlayer/add", "bad_request"), ("/api/textedit/locate", "textedit_bad_request"),
    ("/api/ocr/fix", "ocr_bad_request"), ("/api/richtext/write", "richtext_bad_request"),
    ("/api/structure/write", "structure_bad_request"), ("/api/preferences", "preferences_bad_request"),
])
def test_a_body_that_is_not_json_gets_the_french_coded_refusal(client, path, code):
    r = client.post(path, content=_BODIES[5].encode(),
                    headers={"X-Editor-Token": "t20", "Content-Type": "application/json"})
    assert r.status_code == 422, r.text
    reply = r.json()
    assert reply["error"] == code and isinstance(reply["detail"], str) and set(reply) == {"error", "detail"}, r.text
    if not path.startswith(("/api/structure", "/api/preferences")):  # those read their body themselves
        assert reply["detail"] == INVALID_REQUEST, r.text

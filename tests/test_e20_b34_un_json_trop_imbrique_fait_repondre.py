"""Step 20, closing security pass: a JSON body nested too deep makes nine routes answer 500.

Defect: a body such as ``{"password": "...", "x": [[[[...]]]]}`` (100 000 levels) raises
RecursionError in ``json.loads``. The ``_body`` of ``app/routes/structure.py`` (protect, unprotect,
write, metadata, redactions) and ``_sources`` of ``app/routes/pages.py`` (insert, merge,
images-to-pdf) catch only ValueError, so the server answers ``500 Internal Server Error`` in plain
text instead of a refusal. ``app/routes/preferences.py`` already catches RecursionError.
Expected (recipe 20, point 10, and B20): a forged body gets a coded refusal (4xx, JSON
``{"error": ..., "detail": ...}``) that does not quote it; no route answers 5xx to a body.
"""

from __future__ import annotations

import importlib
import pkgutil

import pytest

PASSWORD = "Imbriqu3-MotDePasse"
DEPTH = 100_000
BODY = ('{"password": "' + PASSWORD + '", "current_owner_password": "' + PASSWORD + '", "x": '
        + "[" * DEPTH + "]" * DEPTH + "}").encode()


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
    return TestClient(create_app(token="t20j", port=8022), base_url="http://127.0.0.1:8022",
                      raise_server_exceptions=False)


def test_a_body_nested_too_deep_is_refused_not_a_server_error(client):
    import json
    routes = _routes()
    if not any(p == "/api/structure/unprotect" for _, _, p in routes):
        raise RuntimeError("precondition: the route /api/structure/unprotect was not found")
    # precondition: the body is one that json.loads cannot read for its depth
    try:
        json.loads(BODY)
    except RecursionError:
        pass
    else:
        raise RuntimeError("precondition: the forged body was read by json.loads")
    faults = []
    for module, method, path in routes:
        r = client.request(method, path, content=BODY,
                           headers={"X-Editor-Token": "t20j", "Content-Type": "application/json"})
        where = f"{module} {method} {path} -> {r.status_code} {r.text[:80]}"
        if PASSWORD in r.text:
            faults.append("quotes the body: " + where)
        if r.status_code >= 500:
            faults.append("server error: " + where)
    assert not faults, f"{len(faults)} of {len(routes)} routes:\n" + "\n".join(faults)

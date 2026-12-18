"""Step 16, defect: the 422 reply of /api/document/open-path quotes the password sent.

Defect: a body of ``POST /api/document/open-path`` that FastAPI rejects (no ``path``, or a
``password`` that is not a string) gets the default 422 reply of FastAPI, whose ``input``
field copies the body: the password sent to open the PDF is written back in the reply.
Expected (prompt of the security pass, property 3; recipe 16, point 7: the password given at
the opening appears in no reply of the API and no error message): no reply of the routes, an
error included, holds the password.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request

import pytest

PASSWORD = "Ouv3rt-R422x"


class Precondition(Exception):
    """The setting of the test did not happen (not the defect)."""


def _post(server, path: str, body: dict) -> tuple[int, str]:
    req = urllib.request.Request(server.url + path, data=json.dumps(body).encode(), method="POST",
                                 headers={**server.headers(), "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as reply:
            return reply.status, reply.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as err:
        return err.code, err.read().decode("utf-8", "replace")


@pytest.mark.parametrize("body", [{"password": PASSWORD}, {"path": "x.pdf", "password": [PASSWORD]}],
                         ids=["no-path", "password-not-a-string"])
def test_error_reply_does_not_quote_the_password(make_server, body):
    server = make_server()
    status, text = _post(server, "/api/document/open-path", body)
    if status < 400:
        raise Precondition(f"the body was not refused: {status}")
    assert PASSWORD not in text, f"reply {status} quotes the password: {text}"
    reply = json.loads(text)
    assert status == 422 and reply["error"] == "bad_request", text
    # the page shows "Erreur inattendue : " + detail for a code it does not translate
    assert reply["detail"] == "Cette action n'a pas abouti. Réessayez.", text


# Step 20 (B10): the whole category. Every POST or PUT route of every module of app/routes gets
# bodies forged to fail validation, the password in every value; no reply quotes it, and every
# refusal is coded ({"error": ...}). The open-file form gets a non-file "file" and a bad "discard".
_FORGED = [
    {"password": PASSWORD},
    {k: [PASSWORD] for k in ("path", "password", "pages", "all", "delta", "before", "overwrite",
                             "discard", "dpi", "confirm_unprotect", "confirm_invalidate_signature")},
    {k: {"x": PASSWORD} for k in ("path", "password", "pages", "all", "overwrite", "discard")},
    [PASSWORD],
    PASSWORD,
]


def _post_routes():
    """(module, method, path) of every POST or PUT route of every module of app/routes."""
    import importlib
    import pkgutil

    import app.routes as package
    found = []
    for info in pkgutil.iter_modules(package.__path__):
        router = getattr(importlib.import_module(f"app.routes.{info.name}"), "router", None)
        for route in getattr(router, "routes", []):
            for method in sorted(getattr(route, "methods", None) or ()):
                if method in ("POST", "PUT") and "{" not in route.path:
                    found.append((info.name, method, route.path))
    return found


# Modules of the routes whose every refusal must also be coded; the others (outside the scope
# of step 20) are only held to never quote the body. A global handler of RequestValidationError
# in app/server.py would code them all.
_CODED = {"document", "pages", "structure", "textlayer"}


def test_no_validation_reply_of_any_route_quotes_the_body(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from app.server import create_app
    monkeypatch.setenv("EDITEUR_PDF_PREFERENCES", str(tmp_path / "preferences.json"))
    client = TestClient(create_app(token="t20", port=8020), base_url="http://127.0.0.1:8020")
    routes = _post_routes()
    assert ("document", "POST", "/api/document/open-path") in routes and len(routes) > 20, routes
    leaks = []
    for module, method, path in routes:
        for body in _FORGED:
            r = client.request(method, path, content=json.dumps(body),
                               headers={"X-Editor-Token": "t20", "Content-Type": "application/json"})
            coded = r.status_code < 400 or "error" in r.json()
            if PASSWORD in r.text or (module in _CODED and not coded):
                leaks.append(f"{method} {path} {json.dumps(body)[:60]} -> {r.status_code} {r.text[:160]}")
    assert not leaks, "\n".join(leaks)


@pytest.mark.parametrize("fields", [{"file": PASSWORD}, {"discard": PASSWORD}],
                         ids=["file-not-a-file", "discard-not-a-bool"])
def test_open_file_refusal_does_not_quote_the_form(make_server, fields):
    import uuid
    server = make_server()
    boundary = uuid.uuid4().hex
    parts = [f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'
             for k, v in fields.items()]
    data = ("".join(parts) + f"--{boundary}--\r\n").encode()
    req = urllib.request.Request(server.url + "/api/document/open-file", data=data, method="POST",
                                 headers={**server.headers(),
                                          "Content-Type": f"multipart/form-data; boundary={boundary}"})
    try:
        with urllib.request.urlopen(req, timeout=30) as reply:
            status, text = reply.status, reply.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as err:
        status, text = err.code, err.read().decode("utf-8", "replace")
    assert status == 422 and PASSWORD not in text, (status, text)
    assert json.loads(text)["error"] == "bad_request", text

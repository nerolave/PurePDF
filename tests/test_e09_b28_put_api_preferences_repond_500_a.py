"""Défaut : un corps JSON imbriqué en profondeur fait répondre PUT /api/preferences par une erreur 500.

Recette 09, point 12 : la route app/routes/preferences.py n'accepte que {"theme": "clair" | "sombre"}
et refuse toute autre entrée en français, sans erreur 500. Un corps de 10 Ko fait de 5 000 crochets
(ou accolades) imbriqués, envoyé avec le jeton, reçoit 500 « Internal Server Error » au lieu du refus
422 au code preferences_bad_request que la page traduit : json.loads lève RecursionError, que la
lecture du corps ne rattrape pas.

Attendu : 422 et le code preferences_bad_request, aucun fichier de préférences écrit.
"""

from __future__ import annotations

import httpx
import pytest

DEPTH = 5000

BODIES = {
    "theme_en_tableaux": b'{"theme": ' + b"[" * DEPTH + b"]" * DEPTH + b"}",
    "tableau_nu": b"[" * DEPTH + b"]" * DEPTH,
    "objets": b'{"a": ' * DEPTH + b"1" + b"}" * DEPTH,
}


@pytest.fixture
def prefs_file(tmp_path, monkeypatch):
    target = tmp_path / "prefs" / "preferences.json"
    monkeypatch.setenv("EDITEUR_PDF_PREFERENCES", str(target))
    return target


@pytest.mark.parametrize("name", sorted(BODIES))
def test_deeply_nested_body_is_refused_without_500(make_server, prefs_file, name):
    server = make_server()
    url = server.url + "/api/preferences"
    headers = {**server.headers(), "Content-Type": "application/json"}

    # precondition: the route is there and the server answers a well formed body
    probe = httpx.get(url, headers=server.headers(), timeout=10)
    assert probe.status_code == 200 and probe.json() == {"theme": "clair"}, probe.text

    r = httpx.put(url, content=BODIES[name], headers=headers, timeout=30)
    assert r.status_code == 422, (r.status_code, r.text[:200])
    assert r.json()["error"] == "preferences_bad_request"
    assert not prefs_file.exists()

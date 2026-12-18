"""Défaut : un fichier de préférences au JSON imbriqué en profondeur fait répondre GET et PUT
/api/preferences par une erreur 500, et le thème ne peut plus être retenu.

app/routes/preferences.py promet qu'un fichier illisible donne le thème par défaut « clair » sans
erreur, et la recette 09 (point 12) veut la route sans erreur 500. Un fichier preferences.json de
10 Ko, {"theme": [[[...]]]} sur 5 000 niveaux, fait lever RecursionError à json.loads dans read(),
qui n'attrape que OSError et ValueError : GET répond 500, et PUT {"theme": "sombre"}, qui relit le
fichier avant d'écrire, répond 500 lui aussi, à chaque essai, sans jamais remplacer le fichier.

Attendu : GET répond 200 {"theme": "clair"} ; PUT {"theme": "sombre"} répond 200 et le fichier
contient ensuite {"theme": "sombre"}.
"""

from __future__ import annotations

import json

import httpx
import pytest

DEPTH = 5000


@pytest.fixture
def nested_file(tmp_path, monkeypatch):
    target = tmp_path / "prefs" / "preferences.json"
    monkeypatch.setenv("EDITEUR_PDF_PREFERENCES", str(target))
    target.parent.mkdir(parents=True)
    target.write_text('{"theme": ' + "[" * DEPTH + "]" * DEPTH + "}", encoding="utf-8")
    return target


def test_nested_file_gives_the_default_theme(make_server, nested_file):
    server = make_server()
    # precondition: the file is there, of the size announced, and valid JSON nesting
    assert nested_file.stat().st_size > 2 * DEPTH
    r = httpx.get(server.url + "/api/preferences", headers=server.headers(), timeout=10)
    assert r.status_code == 200, (r.status_code, r.text[:200])
    assert r.json() == {"theme": "clair"}


def test_nested_file_is_replaced_by_the_chosen_theme(make_server, nested_file):
    server = make_server()
    url = server.url + "/api/preferences"
    r = httpx.put(url, json={"theme": "sombre"}, headers=server.headers(), timeout=10)
    assert r.status_code == 200, (r.status_code, r.text[:200])
    assert json.loads(nested_file.read_text(encoding="utf-8")) == {"theme": "sombre"}

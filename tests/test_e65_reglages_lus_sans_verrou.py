"""Step 65, B22 (58/B06, point 26 of the recipe): a read of ``GET /api/options/reglages`` does not
create ``options.lock``.

The docstring of app/routes/options.py says « A reading creates nothing », but ``read_reglages()``
and ``read()`` took the lock through ``_locked()``, which opens ``options.lock`` with ``O_CREAT``:
a folder holding only ``options.json`` gained ``options.lock`` at the first read. Expected (rule of
step 65: a read neither creates nor takes a lock for writing): the folder stays as it was, and the
settings stored are read.
"""

from __future__ import annotations

import json

import httpx
import pytest

from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401 - autouse: never the real folder of the preferences


@pytest.fixture
def folder(tmp_path, monkeypatch):
    where = tmp_path / "prefs"
    where.mkdir()
    monkeypatch.setenv("EDITEUR_PDF_PREFERENCES", str(where / "preferences.json"))
    return where


@pytest.mark.parametrize("route", ["/api/options/reglages", "/api/options"])
def test_a_read_creates_no_lock(make_server, folder, route):
    stored = json.dumps({"fond_clair": "papier", "reglages": {"secours_intervalle": 120}})
    (folder / "options.json").write_text(stored, encoding="utf-8")
    server = make_server()
    r = httpx.get(server.url + route, headers=server.headers(), timeout=20)
    assert r.status_code == 200, r.text
    assert r.json().get("secours_intervalle", 120) == 120 and r.json().get("fond_clair", "papier") == "papier"
    assert sorted(p.name for p in folder.iterdir()) == ["options.json"]
    assert (folder / "options.json").read_text(encoding="utf-8") == stored

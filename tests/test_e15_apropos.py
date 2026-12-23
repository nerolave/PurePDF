"""Step 15, recipe points 1 to 3: the history of the versions and GET /api/apropos, without interface.

Recipe .claude/conv/editeur-pdf/recettes/15.md. app/versions.py keeps HISTORY (most recent
first) and CREATOR; app.__version__ (app/__init__.py) stays the single source of the version,
and the first entry of HISTORY must be that version: bumping __version__ without a line of
history fails here. The route app/routes/apropos.py serves them read only, behind the token
and the local Host, without app.engine and without network.
"""

from __future__ import annotations

import ast
import builtins
import datetime
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import httpx
import pytest

import app
try:
    from app import versions
except ImportError:  # before step 15 (negative control): the tests fail on their assertions
    import types

    versions = types.SimpleNamespace(HISTORY=(), CREATOR=None)

ROOT = Path(__file__).resolve().parents[1]
STEP_MODULES = [ROOT / "app" / "versions.py", ROOT / "app" / "routes" / "apropos.py"]
FORBIDDEN_IMPORTS = ("app.engine", "urllib", "http.client", "requests", "socket", "httpx", "aiohttp")


def history_errors(version: str, history) -> list[str]:
    """What is wrong with `history` for the current `version` (empty list: nothing)."""
    errors = []
    if not history:
        return ["HISTORY is empty"]
    same = [e for e in history if e.get("version") == version]
    if len(same) != 1:
        errors.append(f"{len(same)} entries for the version {version!r}, one expected")
    if history[0].get("version") != version:
        errors.append(f"the first entry is {history[0].get('version')!r}, not the current {version!r}")
    numbers = []
    dates = []
    for entry in history:
        if set(entry) != {"version", "date", "changes"}:
            errors.append(f"fields of {entry!r}")
            continue
        if not re.fullmatch(r"\d+\.\d{2}", entry["version"]):
            errors.append(f"version {entry['version']!r} is not major.minor on two digits")
        else:
            major, minor = entry["version"].split(".")
            numbers.append((int(major), int(minor)))
        try:
            if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", entry["date"]):
                raise ValueError(entry["date"])
            dates.append(datetime.date.fromisoformat(entry["date"]))
        except (TypeError, ValueError):
            errors.append(f"date {entry['date']!r} is not YYYY-MM-DD")
        changes = entry["changes"]
        if isinstance(changes, str) or not changes or not all(isinstance(c, str) and c.strip() for c in changes):
            errors.append(f"changes of {entry['version']!r} must be a non empty list of sentences")
    if numbers != sorted(numbers, reverse=True) or len(set(numbers)) != len(numbers):
        errors.append(f"versions not strictly from the most recent: {numbers}")
    if dates != sorted(dates, reverse=True):
        errors.append(f"dates not from the most recent: {dates}")
    return errors


# ---- point 1 -----------------------------------------------------------------------------

def test_history_starts_with_the_current_version_once():
    assert app.__version__ == "1.47"
    assert history_errors(app.__version__, versions.HISTORY) == []


def test_a_version_bumped_without_a_line_of_history_is_caught():
    errors = history_errors("9.99", versions.HISTORY)
    assert any("first entry" in e for e in errors) and any("0 entries" in e for e in errors), errors


def test_the_check_refuses_a_malformed_history():
    good = {"version": "1.00", "date": "2026-11-16", "changes": ["Une phrase."]}
    assert history_errors("1.00", [good]) == []
    assert history_errors("1.00", [{**good, "date": "16/11/2026"}])
    assert history_errors("1.00", [{**good, "changes": []}])
    assert history_errors("1.00", [{**good, "changes": "texte"}])
    assert history_errors("1.00", [good, dict(good)])
    older_first = [{"version": "1.00", "date": "2026-11-16", "changes": ["a"]},
                   {"version": "1.01", "date": "2026-11-20", "changes": ["b"]}]
    assert history_errors("1.00", older_first)


def test_the_first_entry_is_dated_as_the_commit_of_its_version():
    assert versions.HISTORY[0]["date"] == "2026-12-24"


def test_creator_word_for_word():
    assert versions.CREATOR == "Valérian L'HEUDE"


def test_the_changes_of_the_version_are_french_sentences():
    # the entry of 1.19 (tabs), found by its number: newer versions go above it
    text = " ".join(next(e for e in versions.HISTORY if e["version"] == "1.19")["changes"])
    for word in ("onglet", "ctrl+tab", "fermer de force", "nouvelle page vierge", "nouvelles icônes"):
        assert word.lower() in text.lower(), word


# ---- point 2 -----------------------------------------------------------------------------

def _imports(path: Path) -> list[str]:
    names = []
    assert path.is_file(), f"{path} is missing"
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            names += [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom):
            base = node.module or ""
            names.append(base)
            names += [f"{base}.{a.name}" for a in node.names]
    return names


@pytest.mark.parametrize("path", STEP_MODULES, ids=lambda p: p.name)
def test_no_engine_and_no_network_import(path):
    bad = [n for n in _imports(path) if any(n == f or n.startswith(f + ".") for f in FORBIDDEN_IMPORTS)]
    assert not bad, (path.name, bad)
    source = path.read_text(encoding="utf-8")
    assert not re.search(r"\b(open|connect|urlopen|create_connection)\s*\(", source), path.name


def test_loading_the_route_loads_no_engine_nor_network_module():
    # FastAPI itself loads http.client: only what the route adds beyond it counts
    code = ("import sys, fastapi; before=set(sys.modules);"
            "import app.routes.apropos as r; r.get_about();"
            "bad=[m for m in sys.modules if m.startswith('app.engine') or (m not in before and "
            "(m.split('.')[0] in ('urllib','http','requests','socket','httpx')))];print(bad)")
    # the conftest may put the site-packages of the project .venv in sys.path (a Python of the
    # machine without FastAPI, as the negative control of clore uses): the child gets that path too
    env = dict(os.environ, PYTHONPATH=os.pathsep.join([str(ROOT), *sys.path]))
    out = subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=env, capture_output=True,
                         text=True, timeout=60)
    assert out.returncode == 0, out.stderr
    assert out.stdout.strip() == "[]", out.stdout


# ---- point 3 -----------------------------------------------------------------------------

@pytest.fixture
def server(make_server):
    return make_server()


def test_get_gives_version_history_creator_and_sections(server):
    r = httpx.get(server.url + "/api/apropos", headers=server.headers(), timeout=10)
    assert r.status_code == 200
    data = r.json()
    assert data["version"] == app.__version__
    assert data["history"] == [dict(e, changes=list(e["changes"])) for e in versions.HISTORY]
    assert [e["version"] for e in data["history"]][0] == app.__version__
    assert data["creator"] == "Valérian L'HEUDE"
    privacy = " ".join(data["privacy"])
    assert "127.0.0.1" in privacy and "Internet" in privacy and "mise à jour" in privacy
    # step 77 (B14): here, outside the installed executable, no daily search is named
    assert "Aucune recherche de mise à jour en ligne" in privacy
    assert "Rechercher les mises à jour chaque jour" not in privacy
    keys = {s["keys"]: s["action"] for s in data["shortcuts"]}
    for k in ("Ctrl+S", "Ctrl+Z", "Ctrl+Y", "Ctrl+clic", "Molette"):
        assert k in keys, k
    # step 29: the keys of « Préparer » of the task « Formulaire »
    for k in ("Flèches", "Maj+flèches", "Suppr", "Échap"):
        assert "Préparer" in keys[k], k
    # step 30 (recette 30, point 20): copy, multiple selection, the proposals let go
    for k in ("Ctrl+glisser", "Maj+clic"):
        assert "Préparer" in keys[k], k
    assert "propositions" in keys["Échap"]
    licenses = " ".join(data["licenses"])
    for word in ("PyMuPDF", "AGPL", "logiciel libre", "github.com/nerolave/PurePDF", "pywebview", "WebView2",
                 "Tesseract", "fra", "eng"):
        assert word in licenses, word
    assert "usage personnel" not in licenses


@pytest.mark.parametrize("method", ["POST", "PUT", "PATCH", "DELETE"])
def test_only_get_is_accepted(server, method):
    r = httpx.request(method, server.url + "/api/apropos", headers=server.headers(), json={}, timeout=10)
    assert r.status_code == 405, (method, r.status_code)


def test_without_token_or_with_a_foreign_host_refused(server):
    assert httpx.get(server.url + "/api/apropos", timeout=10).status_code == 403
    r = httpx.get(server.url + "/api/apropos", headers={**server.headers(), "Host": "example.com"}, timeout=10)
    assert r.status_code == 403
    r = httpx.get(server.url + "/api/apropos", headers={"X-Editor-Token": "0" * 32}, timeout=10)
    assert r.status_code == 403


def test_the_route_writes_nothing(server, monkeypatch):
    written = []
    real_open = builtins.open

    def spy_open(file, mode="r", *args, **kwargs):
        if any(c in mode for c in "wax+"):
            written.append(("open", str(file), mode))
        return real_open(file, mode, *args, **kwargs)

    monkeypatch.setattr(builtins, "open", spy_open)
    for name in ("replace", "rename", "remove", "unlink", "mkdir", "makedirs"):
        real = getattr(os, name)
        monkeypatch.setattr(os, name, lambda *a, _n=name, _r=real, **k: (written.append((_n, a)), _r(*a, **k))[1])
    real_mkstemp = tempfile.mkstemp
    monkeypatch.setattr(tempfile, "mkstemp",
                        lambda *a, **k: (written.append(("mkstemp", a)), real_mkstemp(*a, **k))[1])
    for _ in range(3):
        assert httpx.get(server.url + "/api/apropos", headers=server.headers(), timeout=10).status_code == 200
    assert written == []

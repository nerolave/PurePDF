"""Step 09, recipe point 12: the theme is kept by the local server, app/routes/preferences.py.

GET gives {"theme": ...} ("clair" when the file is missing or unreadable, without error);
PUT or POST accepts only {"theme": "clair" | "sombre"} and refuses anything else with the
code preferences_bad_request (422, translated by the page), never a 500; the file is
written through a temporary file then replaced. EDITEUR_PDF_PREFERENCES points every
test at a file of its own, never %APPDATA%.
"""

from __future__ import annotations

import json
import os

import httpx
import pytest

from app.routes import preferences


@pytest.fixture
def prefs_file(tmp_path, monkeypatch):
    target = tmp_path / "sub" / "preferences.json"
    monkeypatch.setenv("EDITEUR_PDF_PREFERENCES", str(target))
    return target


@pytest.fixture
def api(make_server, prefs_file):
    server = make_server()

    def call(method, body=None, raw=None, headers=True):
        kwargs = {"timeout": 10}
        if raw is not None:
            kwargs["content"] = raw
            kwargs["headers"] = {**server.headers(), "Content-Type": "application/json"}
        elif body is not None:
            kwargs["json"] = body
            kwargs["headers"] = server.headers()
        else:
            kwargs["headers"] = server.headers()
        if not headers:
            kwargs["headers"] = {}
        return httpx.request(method, server.url + "/api/preferences", **kwargs)

    return call


def test_path_is_taken_from_the_variable_else_appdata(prefs_file, monkeypatch):
    assert preferences.preferences_path() == prefs_file
    monkeypatch.delenv("EDITEUR_PDF_PREFERENCES")
    monkeypatch.setenv("APPDATA", r"C:\Users\Quelqu'un\AppData\Roaming")
    assert str(preferences.preferences_path()).endswith(os.path.join("Roaming", "EditeurPDF", "preferences.json"))


def test_missing_file_gives_clair(api, prefs_file):
    assert not prefs_file.exists()
    r = api("GET")
    assert r.status_code == 200 and r.json() == {"theme": "clair"}
    assert not prefs_file.exists()


@pytest.mark.parametrize("content", [b"", b"{not json", b"[1, 2]", b'{"theme": "rose"}', b"\xff\xfe\x00"])
def test_unreadable_file_gives_clair(api, prefs_file, content):
    prefs_file.parent.mkdir(parents=True)
    prefs_file.write_bytes(content)
    r = api("GET")
    assert r.status_code == 200 and r.json() == {"theme": "clair"}


@pytest.mark.parametrize("method", ["PUT", "POST"])
@pytest.mark.parametrize("theme", ["sombre", "clair"])
def test_theme_is_written_then_read(api, prefs_file, method, theme):
    r = api(method, {"theme": theme})
    assert r.status_code == 200 and r.json() == {"theme": theme}
    assert json.loads(prefs_file.read_text(encoding="utf-8")) == {"theme": theme}
    assert api("GET").json() == {"theme": theme}


@pytest.mark.parametrize("body", [
    {"theme": "rose"}, {"theme": ""}, {"theme": None}, {"theme": 1}, {"theme": ["sombre"]},
    {"theme": "Sombre"}, {}, {"theme": "sombre", "other": 1}, {"other": "sombre"},
    ["sombre"], "sombre", 1, None,
])
def test_anything_else_is_refused_without_500(api, prefs_file, body):
    r = api("PUT", raw=json.dumps(body).encode())
    assert r.status_code == 422
    assert r.json()["error"] == "preferences_bad_request"
    assert not prefs_file.exists()


@pytest.mark.parametrize("raw", [b"", b"{", b"theme=sombre", b"\xff"])
def test_a_body_that_is_not_json_is_refused(api, prefs_file, raw):
    r = api("PUT", raw=raw)
    assert r.status_code == 422 and r.json()["error"] == "preferences_bad_request"


def test_a_refusal_keeps_the_stored_theme(api, prefs_file):
    api("PUT", {"theme": "sombre"})
    api("PUT", {"theme": "violet"})
    assert api("GET").json() == {"theme": "sombre"}


def test_token_is_required(api):
    assert api("GET", headers=False).status_code == 403
    assert api("PUT", {"theme": "sombre"}, headers=False).status_code == 403


def test_write_goes_through_a_temporary_file(prefs_file, monkeypatch):
    """The file is replaced by os.replace from a temporary file of the same folder: a write
    that fails half way leaves the old file whole, and no temporary file behind."""
    preferences.write({"theme": "sombre"})
    seen = []
    real_replace = os.replace

    def spy(src, dst):
        seen.append((os.path.dirname(os.path.abspath(src)), open(src, encoding="utf-8").read(), str(dst)))
        return real_replace(src, dst)

    monkeypatch.setattr(preferences.os, "replace", spy)
    preferences.write({"theme": "clair"})
    assert seen == [(str(prefs_file.parent), '{"theme": "clair"}', str(prefs_file))]

    def broken(src, dst):
        raise OSError("disk full")

    monkeypatch.setattr(preferences.os, "replace", broken)
    with pytest.raises(Exception) as caught:
        preferences.write({"theme": "sombre"})
    assert getattr(caught.value, "code", None) == "preferences_write_failed"
    assert json.loads(prefs_file.read_text(encoding="utf-8")) == {"theme": "clair"}
    assert sorted(p.name for p in prefs_file.parent.iterdir()) == ["preferences.json"]


def test_the_executable_finds_the_route():
    """packaging/EditeurPDF.spec lists every module of app.routes as a hidden import."""
    from pathlib import Path

    spec = (Path(__file__).resolve().parents[1] / "packaging" / "EditeurPDF.spec").read_text(encoding="utf-8")
    assert 'for package in ("routes", "engine")' in spec and 'glob("*.py")' in spec
    assert (Path(__file__).resolve().parents[1] / "app" / "routes" / "preferences.py").is_file()

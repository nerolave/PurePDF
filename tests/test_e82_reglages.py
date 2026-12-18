"""Step 82, recette points 2, 3 and 4 without a page: the two settings of the visual aids.

« aides_visuelles » (the option « Aides visuelles sur la page » of « Options ») and « aides_affichees »
(the button of the zoom bar) are settings of GET and PUT /api/options/reglages, true by default (the
aids shown, as before the step), kept in options.json between two launches, any other value refused.
Point 4: the engine, the routes of the document and the print view never read them; the aids are a
style of the page only (app/static/aides_visuelles.js).
"""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest

from app.routes import options
from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401 - autouse: never the real folder of the preferences

ROOT = Path(__file__).resolve().parents[1]
KEYS = ("aides_visuelles", "aides_affichees")


@pytest.fixture
def folder(tmp_path, monkeypatch):
    where = tmp_path / "prefs"
    where.mkdir()
    monkeypatch.setenv("EDITEUR_PDF_PREFERENCES", str(where / "preferences.json"))
    return where


@pytest.fixture
def api(make_server, folder):
    server = make_server()

    def call(method, body=None):
        kwargs = {"timeout": 10, "headers": server.headers()}
        if body is not None:
            kwargs["json"] = body
        return httpx.request(method, server.url + "/api/options/reglages", **kwargs)

    return call


def test_both_settings_are_true_by_default(api):
    assert all(options.REGLAGES_DEFAULT[key] is True for key in KEYS)
    got = api("GET").json()
    assert {key: got[key] for key in KEYS} == {"aides_visuelles": True, "aides_affichees": True}


@pytest.mark.parametrize("key", KEYS)
def test_each_setting_is_written_kept_and_read_again(api, folder, key):
    r = api("PUT", {key: False})
    assert r.status_code == 200 and r.json()[key] is False
    assert json.loads((folder / "options.json").read_text(encoding="utf-8"))["reglages"] == {key: False}
    # a new reading, as at the next launch, gives it back; the other stays at its default
    other = [k for k in KEYS if k != key][0]
    got = api("GET").json()
    assert got[key] is False and got[other] is True
    assert api("PUT", {key: True}).json()[key] is True
    assert api("GET").json()[key] is True


@pytest.mark.parametrize("value", ["non", 0, 1, None, "false"])
def test_a_value_other_than_true_or_false_is_refused(api, value):
    r = api("PUT", {"aides_visuelles": value})
    assert r.status_code == 422 and r.json().get("error") == "options_bad_request", r.text
    assert api("GET").json()["aides_visuelles"] is True


def test_only_the_page_script_and_the_options_read_the_settings():
    """Point 4: nothing that writes or prints the PDF knows the aids."""
    readers = []
    for path in [*(ROOT / "app").rglob("*.py"), *(ROOT / "app" / "static").glob("*.js")]:
        text = path.read_text(encoding="utf-8")
        if any(key in text for key in KEYS) or "data-aides" in text or "dataset.aides" in text:
            readers.append(path.relative_to(ROOT).as_posix())
    assert sorted(readers) == ["app/routes/options.py", "app/static/aides_visuelles.js", "app/static/options.js"]

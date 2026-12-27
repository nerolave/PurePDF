"""Step 58, recette points 3, 10 and 11 without a page: the settings of the view « Options ».

GET /api/options/reglages gives every setting, its default when options.json is missing, unreadable
or holds an unknown value, without error and without creating anything. PUT or POST takes one to
all settings with a known value and refuses anything else with options_bad_request (422). The
settings live in options.json under « reglages », next to the appearance of step 56: a write of one
family keeps the other, and two processes that write at once lose nothing. The thread of the
copies of rescue follows « secours » and « secours_intervalle » (app/engine/secours.py).
EDITEUR_PDF_PREFERENCES points every test at a folder of its own, never %APPDATA%.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

import httpx
import pymupdf
import pytest

from app.engine import document, secours
from app.routes import options
from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401 - autouse: never the real folder of the preferences

DEFAULTS = {"zoom_ouverture": "100", "affichage_ouverture": "une", "rouvrir_session": True, "secours": True,
            "secours_intervalle": 30, "rappel_obligatoires": True, "demander_portee": True,
            "encadrer_calculs": True, "aides_visuelles": True, "aides_affichees": True, "commentaires_affiches": False, "fond_presentation": "theme",
            "rubrique_options": "apparence"}
LOOK = {"accent": "bleu-electrique", "fond": "graphite", "fond_clair": "papier"}


def settings(**values):
    return {**DEFAULTS, **values}


@pytest.fixture
def folder(tmp_path, monkeypatch):
    where = tmp_path / "prefs"
    where.mkdir()
    monkeypatch.setenv("EDITEUR_PDF_PREFERENCES", str(where / "preferences.json"))
    return where


@pytest.fixture
def api(make_server, folder):
    server = make_server()

    def call(method, body=None, raw=None, path="/api/options/reglages"):
        kwargs = {"timeout": 10, "headers": server.headers()}
        if raw is not None:
            kwargs["content"] = raw
            kwargs["headers"] = {**server.headers(), "Content-Type": "application/json"}
        elif body is not None:
            kwargs["json"] = body
        return httpx.request(method, server.url + path, **kwargs)

    return call


def on_disk(folder: Path) -> dict:
    return json.loads((folder / "options.json").read_text(encoding="utf-8"))


# ---- point 10: reading ---------------------------------------------------------------------

def test_the_defaults_are_the_behaviour_before_the_step():
    assert options.REGLAGES_DEFAULT == DEFAULTS
    assert set(options.REGLAGES) == set(DEFAULTS)


def test_no_file_gives_the_defaults_and_creates_nothing(api, folder):
    r = api("GET")
    assert r.status_code == 200 and r.json() == DEFAULTS
    assert list(folder.iterdir()) == []


def test_no_folder_gives_the_defaults_and_creates_nothing(api, folder):
    folder.rmdir()
    r = api("GET")
    assert r.status_code == 200 and r.json() == DEFAULTS
    assert not folder.exists()


@pytest.mark.parametrize("content", [b"", b"{", b"null", b"[1, 2]", b'"x"', b"\xff\xfe\x00",
                                     b"[" * 5000 + b"]" * 5000, b'{"reglages": 3}', b'{"reglages": [1]}'])
def test_an_unreadable_file_gives_the_defaults(api, folder, content):
    (folder / "options.json").write_bytes(content)
    r = api("GET")
    assert r.status_code == 200 and r.json() == DEFAULTS
    assert (folder / "options.json").read_bytes() == content   # never replaced by a reading


@pytest.mark.parametrize("stored, expected", [
    ({"zoom_ouverture": "largeur", "secours": 1}, settings(zoom_ouverture="largeur")),
    ({"secours_intervalle": 45, "demander_portee": False}, settings(demander_portee=False)),
    ({"secours_intervalle": 60.0}, DEFAULTS),          # 60.0 is no 60
    ({"secours_intervalle": True}, DEFAULTS),          # true is no number
    ({"rouvrir_session": "false"}, DEFAULTS),
    ({"affichage_ouverture": "Deux", "autre": 1}, DEFAULTS),
    ({"zoom_ouverture": "page", "affichage_ouverture": "deux", "rappel_obligatoires": False},
     settings(zoom_ouverture="page", affichage_ouverture="deux", rappel_obligatoires=False)),
])
def test_an_unknown_value_read_gives_its_default(api, folder, stored, expected):
    (folder / "options.json").write_text(json.dumps({**LOOK, "reglages": stored}), encoding="utf-8")
    r = api("GET")
    assert r.status_code == 200 and r.json() == expected


# ---- point 10: writing ---------------------------------------------------------------------

ROUND = [("zoom_ouverture", v) for v in ("largeur", "page", "100")] + \
        [("affichage_ouverture", v) for v in ("deux", "une")] + \
        [("secours_intervalle", v) for v in (60, 120, 300, 30)] + \
        [("fond_presentation", v) for v in ("noir", "theme")] + \
        [(key, v) for key in ("rouvrir_session", "secours", "rappel_obligatoires", "demander_portee",
                                "encadrer_calculs", "aides_visuelles", "aides_affichees")
         for v in (False, True)]


@pytest.mark.parametrize("method", ["PUT", "POST"])
def test_round_trip_of_every_value(api, folder, method):
    for key, value in ROUND:
        r = api(method, {key: value})
        assert r.status_code == 200 and r.json()[key] == value, (key, value, r.text)
        assert api("GET").json()[key] == value
    want = settings(zoom_ouverture="page", affichage_ouverture="deux", rouvrir_session=False, secours=False,
                    secours_intervalle=300, rappel_obligatoires=False, demander_portee=False,
                    encadrer_calculs=False, aides_visuelles=False, aides_affichees=False,
                    fond_presentation="noir")
    assert api(method, want).json() == want
    assert api("GET").json() == want
    assert on_disk(folder) == {"reglages": want}
    # no temporary file left; the lock of the processes is the only other file
    assert sorted(p.name for p in folder.iterdir()) == ["options.json", "options.lock"]


def test_one_setting_written_keeps_the_others(api, folder):
    api("PUT", {"secours_intervalle": 120})
    assert api("PUT", {"zoom_ouverture": "largeur"}).json() == settings(secours_intervalle=120, zoom_ouverture="largeur")
    assert api("PUT", {"secours": False}).json() == settings(secours_intervalle=120, zoom_ouverture="largeur",
                                                             secours=False)


@pytest.mark.parametrize("body", [
    {}, {"zoom": "page"}, {"zoom_ouverture": "Page"}, {"zoom_ouverture": 100}, {"zoom_ouverture": "200"},
    {"affichage_ouverture": "trois"}, {"secours": 1}, {"secours": 0}, {"secours": "true"}, {"secours": None},
    {"secours_intervalle": 45}, {"secours_intervalle": 60.0}, {"secours_intervalle": "60"},
    {"secours_intervalle": True}, {"rouvrir_session": True, "accent": "rose"}, {"accent": "rose"},
    {"demander_portee": [True]}, [], "x", None, 3,
])
def test_a_write_refuses_any_unknown_key_or_value(api, folder, body):
    before = {**LOOK, "reglages": {"secours": False}}
    (folder / "options.json").write_text(json.dumps(before), encoding="utf-8")
    r = api("PUT", raw=json.dumps(body).encode())
    assert r.status_code == 422 and r.json()["error"] == "options_bad_request", r.text
    assert on_disk(folder) == before


@pytest.mark.parametrize("raw", [b"", b"{", b"\xff\xfe", b"[" * 5000 + b"]" * 5000,
                                 json.dumps({"secours": True, "x": "y" * 5000}).encode()])
def test_a_body_that_cannot_be_read_is_refused(api, folder, raw):
    r = api("PUT", raw=raw)
    assert r.status_code == 422 and r.json()["error"] == "options_bad_request", r.text
    assert list(folder.iterdir()) == []


def test_a_write_creates_the_folder(api, folder):
    folder.rmdir()
    assert api("PUT", {"demander_portee": False}).status_code == 200
    assert on_disk(folder) == {"reglages": {"demander_portee": False}}


# ---- the two families of options.json --------------------------------------------------------

def test_a_write_of_the_appearance_keeps_the_settings(api, folder):
    api("PUT", {"secours": False, "zoom_ouverture": "page"})
    r = api("PUT", {"accent": "rose"}, path="/api/options")
    assert r.status_code == 200 and r.json() == {**LOOK, "accent": "rose"}   # the answer of step 56
    assert api("GET").json() == settings(secours=False, zoom_ouverture="page")
    assert on_disk(folder) == {**LOOK, "accent": "rose", "reglages": {"secours": False, "zoom_ouverture": "page"}}


def test_a_write_of_the_settings_keeps_the_appearance(api, folder):
    api("PUT", {"accent": "orange", "fond": "ardoise"}, path="/api/options")
    api("PUT", {"rappel_obligatoires": False})
    assert api("GET", path="/api/options").json() == {**LOOK, "accent": "orange", "fond": "ardoise"}
    assert api("GET").json() == settings(rappel_obligatoires=False)


def test_the_appearance_alone_keeps_the_file_of_step_56(api, folder):
    api("PUT", {"accent": "rose"}, path="/api/options")
    assert on_disk(folder) == {**LOOK, "accent": "rose"}


def test_an_unknown_setting_stored_is_dropped_at_the_next_write(api, folder):
    (folder / "options.json").write_text(json.dumps({"reglages": {"secours": "x", "autre": 1, "secours_intervalle": 60}}),
                                         encoding="utf-8")
    api("PUT", {"demander_portee": False})
    assert on_disk(folder) == {"reglages": {"secours_intervalle": 60, "demander_portee": False}}


CHILD = """
import sys
from app.routes import options
family, key, values = sys.argv[1], sys.argv[2], sys.argv[3].split(",")
for i in range(30):
    value = values[i % len(values)]
    if family == "look":
        options.change({key: value})
    else:
        options.change_reglages({key: int(value) if value.isdigit() else value == "true"})
"""


def test_two_processes_write_without_losing_a_setting(folder):
    """Two tabs are two processes: each change reads, merges and writes under the lock."""
    root = Path(options.__file__).resolve().parents[2]
    env = {**os.environ, "PYTHONPATH": os.pathsep.join(p for p in sys.path if p)}
    runs = [("reglage", "secours_intervalle", "60,120"), ("reglage", "secours", "true,false"),
            ("look", "accent", "rose,cobalt"), ("reglage", "demander_portee", "true,false")]
    procs = [subprocess.Popen([sys.executable, "-c", CHILD, *run], env=env, cwd=root) for run in runs]
    assert [p.wait(timeout=120) for p in procs] == [0, 0, 0, 0]
    final = on_disk(folder)
    assert final == {**LOOK, "accent": "cobalt",
                     "reglages": {"secours_intervalle": 120, "secours": False, "demander_portee": False}}
    assert sorted(p.name for p in folder.iterdir()) == ["options.json", "options.lock"]


def test_the_settings_stored_are_read_again_when_the_file_changes(folder):
    assert options.stored_reglages() == {}
    options.change_reglages({"secours": False})
    assert options.stored_reglages() == {"secours": False}
    options.change_reglages({"secours": True, "secours_intervalle": 300})
    assert options.stored_reglages() == {"secours": True, "secours_intervalle": 300}
    (folder / "options.json").unlink()
    assert options.stored_reglages() == {}


def test_recents_keep_is_read_without_the_probe(api, folder):
    r = api("GET", path="/api/recents/keep")
    assert r.status_code == 200 and r.json() == {"kept": True}
    assert api("POST", {"keep": False}, path="/api/recents/keep").status_code == 200
    assert api("GET", path="/api/recents/keep").json() == {"kept": False}
    assert api("POST", {"keep": True}, path="/api/recents/keep").status_code == 200
    assert api("GET", path="/api/recents/keep").json() == {"kept": True}


# ---- « Copie de secours »: the engine follows the settings ---------------------------------------

def _pdf(tmp_path: Path) -> Path:
    doc = pymupdf.open()
    doc.new_page().insert_text((72, 72), "E58", fontsize=12)
    path = tmp_path / "e58.pdf"
    doc.save(str(path))
    doc.close()
    return path


@pytest.fixture
def changed(tmp_path, folder, monkeypatch):
    """A document modified, the engine told the settings by the route module (as at a launch)."""
    import app.routes.secours  # noqa: F401  configures the engine with options.stored_reglages

    monkeypatch.delenv(secours.ENV_DELAY, raising=False)
    document.open_path(str(_pdf(tmp_path)))
    document.apply("stamp", lambda d: d[0].insert_text((72, 300), "AJOUT", fontsize=12))
    yield
    document.close()
    secours.forget()


def _own() -> Path:
    return secours.folder() / f"{secours.OWN}.pdf"


def test_the_engine_is_told_the_settings_by_the_route():
    import app.routes.secours  # noqa: F401

    assert secours._settings is options.stored_reglages


def test_without_a_setting_the_delay_is_the_one_of_step_52(changed):
    assert secours.enabled() is True
    assert secours.delay() == 30.0
    now = time.monotonic()
    assert secours.tick(now=now) is False
    assert secours.tick(now=now + 29) is False
    assert secours.tick(now=now + 31) is True and _own().exists()


@pytest.mark.parametrize("interval", [60, 120, 300])
def test_the_interval_chosen_is_the_delay(changed, interval):
    options.change_reglages({"secours_intervalle": interval})
    assert secours.delay() == float(interval)
    now = time.monotonic()
    assert secours.tick(now=now) is False
    assert secours.tick(now=now + interval - 1) is False
    assert not _own().exists()
    assert secours.tick(now=now + interval + 1) is True and _own().exists()


def test_the_variable_of_the_tests_wins_over_the_interval(changed, monkeypatch):
    options.change_reglages({"secours_intervalle": 300})
    monkeypatch.setenv(secours.ENV_DELAY, "1")
    assert secours.delay() == 1.0


def test_turned_off_no_copy_is_written_and_the_copy_in_place_goes(changed):
    now = time.monotonic()
    secours.tick(now=now)
    assert secours.tick(now=now + 31) is True and _own().exists()
    document.apply("stamp", lambda d: d[0].insert_text((72, 400), "PLUS", fontsize=12))
    options.change_reglages({"secours": False})
    assert secours.enabled() is False
    assert secours.tick(now=now + 40) is False
    assert not _own().exists()
    assert secours.tick(now=now + 1000) is False and not _own().exists()
    # turned on again: a copy is written again (the thread of the process may take the first look)
    options.change_reglages({"secours": True})
    secours.tick(now=now + 2000)
    secours.tick(now=now + 2031)
    assert _own().exists()


def test_a_setting_that_cannot_be_read_never_stops_the_copies(changed):
    secours.configure(lambda: 1 / 0)
    try:
        assert secours.enabled() is True and secours.delay() == 30.0
    finally:
        secours.configure(options.stored_reglages)

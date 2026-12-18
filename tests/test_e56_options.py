"""Step 56, recette point 4: the options of the appearance are kept by app/routes/options.py.

GET /api/options gives {"accent", "fond", "fond_clair"}, the defaults (« Bleu électrique », « Graphite »,
« Papier ») when the file is missing, unreadable or holds a value unknown, without error and without
writing anything in the folder of the preferences. The accent holds for both themes, « fond » is the
background of the dark theme and « fond_clair » the one of the light theme, two settings apart.
PUT or POST takes one to three keys with a known value and refuses
anything else with options_bad_request (422). The file is options.json next to preferences.json,
written through a temporary file then replaced, under a lock shared by the processes.
EDITEUR_PDF_PREFERENCES points every test at a folder of its own, never %APPDATA%.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys

from pathlib import Path

import httpx
import pytest

try:
    from app.routes import options
except ImportError:  # before step 56 (negative control): the tests fail on their assertions
    import types

    options = types.SimpleNamespace(ACCENTS=(), FONDS=(), FONDS_CLAIR=(), DEFAULT={}, __file__=__file__,
                                    store_path=lambda: Path("absent") / "none.json")

ACCENTS = ["bleu-electrique", "cobalt", "glacier", "indigo", "rose", "orange", "framboise", "ambre"]
FONDS = ["graphite", "nuit-bleutee", "noir-profond", "ardoise"]
FONDS_CLAIR = ["papier", "gris-neutre", "blanc-pur", "brume-bleutee", "lin"]
DEFAULT = {"accent": "bleu-electrique", "fond": "graphite", "fond_clair": "papier"}


def looks(**values):
    """The three keys: the defaults, then the values given."""
    return {**DEFAULT, **values}


@pytest.fixture
def folder(tmp_path, monkeypatch):
    where = tmp_path / "prefs"
    where.mkdir()
    monkeypatch.setenv("EDITEUR_PDF_PREFERENCES", str(where / "preferences.json"))
    return where


@pytest.fixture
def api(make_server, folder):
    server = make_server()

    def call(method, body=None, raw=None):
        kwargs = {"timeout": 10, "headers": server.headers()}
        if raw is not None:
            kwargs["content"] = raw
            kwargs["headers"] = {**server.headers(), "Content-Type": "application/json"}
        elif body is not None:
            kwargs["json"] = body
        return httpx.request(method, server.url + "/api/options", **kwargs)

    return call


def test_the_lists_are_those_of_the_recette_in_order():
    assert list(options.ACCENTS) == ACCENTS and list(options.FONDS) == FONDS
    assert list(options.FONDS_CLAIR) == FONDS_CLAIR
    assert options.DEFAULT == DEFAULT
    assert options.store_path().name == "options.json"


def test_the_file_sits_next_to_the_preferences(folder):
    assert options.store_path() == folder / "options.json"


def test_no_file_gives_the_defaults_and_creates_nothing(api, folder):
    r = api("GET")
    assert r.status_code == 200 and r.json() == DEFAULT
    assert sorted(p.name for p in folder.iterdir()) == []


def test_no_folder_gives_the_defaults_and_creates_nothing(api, folder):
    folder.rmdir()
    r = api("GET")
    assert r.status_code == 200 and r.json() == DEFAULT
    assert not folder.exists()


@pytest.mark.parametrize("content", [b"", b"{", b"null", b"[1, 2]", b'"rose"', b"\xff\xfe\x00",
                                     b"[" * 5000 + b"]" * 5000])
def test_an_unreadable_file_gives_the_defaults(api, folder, content):
    (folder / "options.json").write_bytes(content)
    r = api("GET")
    assert r.status_code == 200 and r.json() == DEFAULT
    assert (folder / "options.json").read_bytes() == content   # never replaced by a reading


@pytest.mark.parametrize("stored, expected", [
    ({"accent": "jaune", "fond": "ardoise"}, looks(fond="ardoise")),
    ({"accent": "rose", "fond": "blanc"}, looks(accent="rose")),
    ({"accent": 3, "fond": ["ardoise"]}, DEFAULT),
    ({"accent": "Rose"}, DEFAULT),
    ({"fond": "noir-profond", "autre": 1}, looks(fond="noir-profond")),
    # a background of one theme is no background of the other
    ({"fond": "papier", "fond_clair": "graphite"}, DEFAULT),
    ({"fond_clair": "lin", "fond": "lin"}, looks(fond_clair="lin")),
    ({"accent": "rose"}, looks(accent="rose")),   # a file of the first draft, two keys: the third by default
])
def test_an_unknown_value_read_gives_its_default(api, folder, stored, expected):
    (folder / "options.json").write_text(json.dumps(stored), encoding="utf-8")
    r = api("GET")
    assert r.status_code == 200 and r.json() == expected


def test_a_byte_order_mark_is_read(api, folder):
    (folder / "options.json").write_bytes(b"\xef\xbb\xbf" + json.dumps({"accent": "rose", "fond": "ardoise", "fond_clair": "lin"}).encode())
    assert api("GET").json() == looks(accent="rose", fond="ardoise", fond_clair="lin")


@pytest.mark.parametrize("method", ["PUT", "POST"])
def test_round_trip_of_every_value(api, folder, method):
    for accent in ACCENTS:
        r = api(method, {"accent": accent})
        assert r.status_code == 200 and r.json()["accent"] == accent
    for fond in FONDS:
        r = api(method, {"fond": fond})
        assert r.status_code == 200 and r.json() == looks(accent=ACCENTS[-1], fond=fond)
    for fond_clair in FONDS_CLAIR:
        r = api(method, {"fond_clair": fond_clair})
        assert r.status_code == 200 and r.json() == looks(accent=ACCENTS[-1], fond=FONDS[-1], fond_clair=fond_clair)
    want = {"accent": "rose", "fond": "nuit-bleutee", "fond_clair": "brume-bleutee"}
    r = api(method, want)
    assert r.json() == want
    assert api("GET").json() == want
    on_disk = json.loads((folder / "options.json").read_text(encoding="utf-8"))
    assert on_disk == want
    # no temporary file left; the lock of the processes is the only other file
    assert sorted(p.name for p in folder.iterdir()) == ["options.json", "options.lock"]


def test_one_key_written_keeps_the_other(api, folder):
    api("PUT", {"fond": "ardoise"})
    assert api("PUT", {"accent": "orange"}).json() == looks(accent="orange", fond="ardoise")
    # the two backgrounds are two settings: changing one leaves the other
    assert api("PUT", {"fond_clair": "lin"}).json() == looks(accent="orange", fond="ardoise", fond_clair="lin")
    assert api("PUT", {"fond": "graphite"}).json() == looks(accent="orange", fond_clair="lin")


def test_a_write_creates_the_folder(api, folder):
    folder.rmdir()
    assert api("PUT", {"accent": "glacier"}).status_code == 200
    assert json.loads((folder / "options.json").read_text(encoding="utf-8"))["accent"] == "glacier"


def test_the_preferences_keep_their_form(api, folder):
    api("PUT", {"accent": "rose"})
    assert not (folder / "preferences.json").exists()


@pytest.mark.parametrize("body", [
    {}, {"accent": "jaune"}, {"fond": "blanc"}, {"accent": "rose", "theme": "sombre"}, {"theme": "sombre"},
    {"accent": "Rose"}, {"accent": None}, {"accent": 1}, {"fond": ["ardoise"]}, {"accent": "rose", "fond": "x"},
    {"fond": "papier"}, {"fond_clair": "graphite"}, {"fond_clair": None}, {"fondClair": "lin"},
    {"fond-clair": "lin"},
    [], "rose", None, 3,
])
def test_a_write_refuses_any_unknown_key_or_value(api, folder, body):
    (folder / "options.json").write_text(json.dumps({"accent": "ambre", "fond": "ardoise", "fond_clair": "lin"}), encoding="utf-8")
    r = api("PUT", raw=json.dumps(body).encode())
    assert r.status_code == 422 and r.json()["error"] == "options_bad_request", r.text
    assert json.loads((folder / "options.json").read_text(encoding="utf-8")) == {"accent": "ambre", "fond": "ardoise", "fond_clair": "lin"}


@pytest.mark.parametrize("raw", [b"", b"{", b"\xff\xfe", b"[" * 5000 + b"]" * 5000,
                                 json.dumps({"accent": "rose", "x": "y" * 5000}).encode()])
def test_a_body_that_cannot_be_read_is_refused(api, folder, raw):
    r = api("PUT", raw=raw)
    assert r.status_code == 422 and r.json()["error"] == "options_bad_request", r.text
    assert sorted(p.name for p in folder.iterdir()) == []


def test_a_refusal_never_quotes_the_body(api, folder):
    r = api("PUT", {"accent": "C:\\Users\\secret\\a.pdf"})
    assert r.status_code == 422 and "secret" not in r.text


CHILD = """
import sys
from app.routes import options
key, values = sys.argv[1], sys.argv[2].split(",")
for i in range(40):
    options.change({key: values[i % len(values)]})
"""


def test_two_processes_write_without_losing_the_other_key(folder):
    """Two tabs are two processes: each change reads, merges and writes under the lock."""
    # the children import the app of this copy: they run from its root, which `-c` puts first
    root = Path(options.__file__).resolve().parents[2]
    env = {**os.environ, "PYTHONPATH": os.pathsep.join(p for p in sys.path if p)}
    procs = [subprocess.Popen([sys.executable, "-c", CHILD, "accent", "rose,cobalt"], env=env, cwd=root),
             subprocess.Popen([sys.executable, "-c", CHILD, "fond", "ardoise,noir-profond"], env=env, cwd=root),
             subprocess.Popen([sys.executable, "-c", CHILD, "fond_clair", "lin,blanc-pur"], env=env, cwd=root)]
    assert [p.wait(timeout=120) for p in procs] == [0, 0, 0]
    final = json.loads((folder / "options.json").read_text(encoding="utf-8"))
    assert final == {"accent": "cobalt", "fond": "noir-profond", "fond_clair": "blanc-pur"}
    assert sorted(p.name for p in folder.iterdir()) == ["options.json", "options.lock"]

"""Step 65, B20 (55/B04, point 24 of the recipe): a path with a control character C1 (U+0080 to
U+009F) or DEL (U+007F) is refused in the session and the list of the recent files.

``_valid_path`` of app/routes/recents.py refused only ``ord(c) < 32``: ``POST /api/recents/session``
with ``C:\\e\\u0085.pdf`` kept the path in the session. Expected: the rule of 47 B07 extended to
every control character (Unicode category Cc), for the session told by the page, for the list
(``/open``, ``/pin``, ``/remove``, ``/check``) and for a path read from recents.json.
"""

from __future__ import annotations

import json

import httpx
import pytest

from app.routes import recents
from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401 - autouse: never the real folder of the preferences

CONTROLS = ["\x7f", "\x80", "\x85", "\x9f"]


@pytest.fixture
def prefs(tmp_path, monkeypatch):
    where = tmp_path / "prefs"
    monkeypatch.setenv("EDITEUR_PDF_PREFERENCES", str(where / "preferences.json"))
    return where


def test_a_path_with_a_control_character_c1_or_del_is_refused(make_server, prefs, tmp_path):
    good = tmp_path / "bon.pdf"
    good.write_bytes(b"%PDF-1.4\n")
    server = make_server()

    def post(route, body):
        return httpx.post(server.url + "/api/recents" + route, json=body, headers=server.headers(), timeout=20)

    assert post("/session", {"paths": [str(good)]}).status_code == 200
    answers = {}
    for c in CONTROLS:
        bad = str(tmp_path / f"e{c}.pdf")
        answers[f"session U+{ord(c):04X}"] = post("/session", {"paths": [bad, str(good)]}).status_code
        answers[f"open U+{ord(c):04X}"] = post("/open", {"path": bad}).status_code
    assert answers == {name: 422 for name in answers}, answers
    assert recents.read()["session"] == [str(good)]  # nothing written
    # a path read from the file is dropped as well
    store = prefs / "recents.json"
    data = json.loads(store.read_text(encoding="utf-8"))
    data["session"] = [str(tmp_path / "e\x85.pdf"), str(good)]
    store.write_text(json.dumps(data), encoding="utf-8")
    assert recents.read()["session"] == [str(good)]

"""Step 65, B15 (48/B17, point 18 of the recipe): a place refused for half a character is told so,
not as too long.

``PUT /api/mentions/lieu`` with the raw body ``{"place": "Paris\\udc00"}`` answered 422
« place must be one line of 80 characters at most », and the page said « 80 caractères au plus »,
whereas the place is six characters long. Expected: a refusal that tells its true cause (``reason``
``character`` for an invisible, control or incomplete character, ``length`` for a text too long,
under the same code ``mentions_bad_request``), which the page translates apart; the same for the
text of a mention.
"""

from __future__ import annotations

from pathlib import Path

import httpx
import pytest

from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401 - autouse: never the real folder of the preferences

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def folder(tmp_path, monkeypatch):
    target = tmp_path / "prefs" / "preferences.json"
    monkeypatch.setenv("EDITEUR_PDF_PREFERENCES", str(target))
    return target.parent


def test_a_place_with_half_a_character_is_refused_for_that_cause(make_server, folder):
    server = make_server()
    headers = {**server.headers(), "Content-Type": "application/json"}

    def put(raw: str, route: str = "/lieu", method: str = "PUT"):
        return httpx.request(method, server.url + "/api/mentions" + route, content=raw.encode("ascii"),
                             headers=headers, timeout=20)

    refused = {}
    for name, raw in (("place, half a character", '{"place": "Paris\\udc00"}'),
                      ("place, control character", '{"place": "Paris\\u0007"}')):
        r = put(raw)
        refused[name] = (r.status_code, r.json().get("reason"), "80" in r.json().get("detail", ""))
    r = put('{"text": "Lu et approuv\\udc00"}', "", "POST")
    refused["mention, half a character"] = (r.status_code, r.json().get("reason"), "200" in r.json().get("detail", ""))
    assert refused == {name: (422, "character", False) for name in refused}, refused
    # a place too long keeps the refusal of its length
    r = put('{"place": "%s"}' % ("a" * 81))
    assert (r.status_code, r.json()["error"], r.json()["reason"]) == (422, "mentions_bad_request", "length"), r.text
    assert not (folder / "mentions.json").exists()  # nothing written


def test_the_page_tells_the_place_refused_for_a_character_apart():
    script = (ROOT / "app" / "static" / "mentions.js").read_text(encoding="utf-8")
    assert 'character: "Ce lieu' in script

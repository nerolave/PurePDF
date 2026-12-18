"""Step 48, « Mes mentions »: the store and the routes of app/routes/mentions.py.

mentions.json lives in the folder of the preferences (EDITEUR_PDF_PREFERENCES points it to a
folder of the test, never the real one): mentions added, changed, deleted, moved; the two
computed entries (the date of the day, « Fait à …, le … » with the place set once); the last
style of the tool « Texte », in its own file style_texte.json, removed by « Réinitialiser le
style »; each file missing, empty or damaged reads as empty without touching the other; bad
inputs refused without a 500 and without a write; no text of a mention in an error.
"""

from __future__ import annotations

import datetime
import json

import httpx
import pytest

from app.routes import mentions


@pytest.fixture
def store(tmp_path, monkeypatch):
    target = tmp_path / "prefs" / "preferences.json"
    monkeypatch.setenv("EDITEUR_PDF_PREFERENCES", str(target))
    return target.parent / "mentions.json"


@pytest.fixture
def api(make_server, store):
    server = make_server()

    def call(method, path="", body=None):
        kwargs = {"timeout": 10, "headers": server.headers()}
        if body is not None:
            kwargs["json"] = body
        return httpx.request(method, server.url + "/api/mentions" + path, **kwargs)

    call.server = server
    return call


def _texts(reply):
    return [m["text"] for m in reply.json()["mentions"]]


def test_store_is_beside_the_preferences_and_empty_at_first(api, store):
    assert mentions.path() == store
    r = api("GET")
    assert r.status_code == 200
    data = r.json()
    assert data["mentions"] == [] and data["place"] == "" and "style" not in data
    assert api("GET", "/style").json() == {"style": None}
    assert [c["key"] for c in data["computed"]] == ["date", "fait"]
    assert not store.exists()  # a read writes nothing


def test_the_date_is_computed_each_time_and_the_place_set_once(api, store, monkeypatch):
    monkeypatch.setattr(mentions, "today", lambda: datetime.date(2026, 11, 29))
    date, fait = api("GET").json()["computed"]
    assert date == {"key": "date", "label": "Date du jour", "text": "29/11/2026"}
    assert fait == {"key": "fait", "label": "Fait à …, le …", "text": None}  # no place yet
    r = api("PUT", "/lieu", {"place": "  Besançon "})
    assert r.status_code == 200 and r.json()["place"] == "Besançon"
    assert r.json()["computed"][1]["text"] == "Fait à Besançon, le 29/11/2026"
    assert json.loads(store.read_text(encoding="utf-8"))["place"] == "Besançon"
    monkeypatch.setattr(mentions, "today", lambda: datetime.date(2027, 1, 5))
    texts = [c["text"] for c in api("GET").json()["computed"]]
    assert texts == ["05/01/2027", "Fait à Besançon, le 05/01/2027"]  # computed, never stored
    assert "2026" not in store.read_text(encoding="utf-8")
    assert api("PUT", "/lieu", {"place": ""}).json()["computed"][1]["text"] is None
    for bad in ({"place": "x" * 81}, {"place": 3}, {"place": "a\nb"}, {}, {"lieu": "Paris"}):
        r = api("PUT", "/lieu", bad)
        assert r.status_code == 422 and r.json()["error"] == "mentions_bad_request", bad


def test_mentions_are_added_changed_moved_and_deleted(api, store):
    assert _texts(api("POST", "", {"text": "Lu et approuvé"})) == ["Lu et approuvé"]
    assert _texts(api("POST", "", {"text": "  Bon pour accord  "})) == ["Lu et approuvé", "Bon pour accord"]
    r = api("POST", "", {"text": "Certifié conforme à l'original"})
    first, second, third = (m["id"] for m in r.json()["mentions"])
    assert len({first, second, third}) == 3
    assert _texts(api("GET")) == ["Lu et approuvé", "Bon pour accord", "Certifié conforme à l'original"]
    stored = json.loads(store.read_text(encoding="utf-8"))
    assert [m["text"] for m in stored["mentions"]] == _texts(api("GET"))
    assert sorted(p.name for p in store.parent.iterdir() if p.suffix != ".lock") == ["mentions.json"]  # no temporary file left

    assert _texts(api("PUT", "/" + second, {"text": "Bon pour accord, lu et approuvé"}))[1] == \
        "Bon pour accord, lu et approuvé"
    assert _texts(api("POST", "/" + third + "/monter")) == [
        "Lu et approuvé", "Certifié conforme à l'original", "Bon pour accord, lu et approuvé"]
    assert _texts(api("POST", "/" + first + "/monter"))[0] == "Lu et approuvé"  # already the first
    assert _texts(api("POST", "/" + first + "/descendre"))[1] == "Lu et approuvé"
    assert _texts(api("DELETE", "/" + first)) == ["Certifié conforme à l'original", "Bon pour accord, lu et approuvé"]
    assert _texts(api("GET")) == ["Certifié conforme à l'original", "Bon pour accord, lu et approuvé"]
    for method, path, body in (("PUT", "/" + first, {"text": "x"}), ("DELETE", "/" + first, None),
                               ("POST", "/" + first + "/monter", None), ("DELETE", "/deadbeef", None)):
        r = api(method, path, body)
        assert r.status_code == 404 and r.json()["error"] == "mentions_unknown", (method, path)


@pytest.mark.parametrize("body", [{"text": ""}, {"text": "   "}, {"text": "x" * 201}, {"text": "a\nb"},
                                  {"text": "a​b"}, {"text": 12}, {"text": None}, {}, [], "x",
                                  {"text": "ok", "more": 1}])
def test_a_bad_mention_is_refused_and_nothing_is_written(api, store, body):
    r = api("POST", "", body)
    assert r.status_code == 422 and r.json()["error"] == "mentions_bad_request", r.text
    assert not store.exists()


def test_the_list_is_bounded(api, store):
    for i in range(mentions.MAX_MENTIONS):
        assert api("POST", "", {"text": f"mention {i}"}).status_code == 200
    r = api("POST", "", {"text": "une de trop"})
    assert r.status_code == 422 and r.json()["error"] == "mentions_too_many"
    assert len(api("GET").json()["mentions"]) == mentions.MAX_MENTIONS


def test_the_style_of_texte_is_kept_in_its_own_file_bounded_and_reset(api, store):
    style_file = store.parent / "style_texte.json"
    r = api("PUT", "/style", {"font": "tiro", "size": 20, "color": "#1E40AF"})
    assert r.status_code == 200 and r.json() == {"style": {"font": "tiro", "size": 20.0, "color": "#1e40af"}}
    assert api("GET", "/style").json()["style"] == {"font": "tiro", "size": 20.0, "color": "#1e40af"}
    assert json.loads(style_file.read_text(encoding="utf-8")) == {"font": "tiro", "size": 20.0, "color": "#1e40af"}
    assert not store.exists()  # the style is not in mentions.json
    api("POST", "", {"text": "Lu et approuvé"})
    assert "style" not in json.loads(store.read_text(encoding="utf-8"))
    assert api("GET", "/style").json()["style"]["font"] == "tiro"
    for bad in ({"font": "tiro", "size": 1, "color": "#000000"}, {"font": "tiro", "size": 145, "color": "#000000"},
                {"font": "", "size": 12, "color": "#000000"}, {"font": "tiro", "size": "12", "color": "#000000"},
                {"font": "tiro", "size": 12, "color": "blue"}, {"font": "tiro", "size": True, "color": "#000000"},
                {"font": "tiro", "size": 12}, {"font": "x" * 201, "size": 12, "color": "#000000"}):
        r = api("PUT", "/style", bad)
        assert r.status_code == 422 and r.json()["error"] == "mentions_bad_request", bad
    assert api("GET", "/style").json()["style"]["size"] == 20.0
    # « Réinitialiser le style »: the file goes, the mentions stay
    r = api("DELETE", "/style")
    assert r.status_code == 200 and r.json() == {"style": None}
    assert not style_file.exists() and _texts(api("GET")) == ["Lu et approuvé"]
    assert api("DELETE", "/style").status_code == 200  # nothing to remove: no error


DAMAGED = [b"", b"{broken", b"[1, 2]", b"null", b"\xff\xfe\x00", b"[" * 100000]


def _short(content: bytes) -> str:
    """The id of a damaged content: its first bytes (one is a JSON nested 100 000 times)."""
    return content[:24].decode("latin-1") + ("..." if len(content) > 24 else "")


@pytest.mark.parametrize("content", DAMAGED, ids=_short)
def test_damaged_mentions_leave_the_style_intact(api, store, content):
    api("PUT", "/style", {"font": "cour", "size": 14, "color": "#112233"})
    store.write_bytes(content)
    r = api("GET")
    assert r.status_code == 200 and r.json()["mentions"] == [] and r.json()["place"] == ""
    assert api("GET", "/style").json()["style"] == {"font": "cour", "size": 14.0, "color": "#112233"}
    assert _texts(api("POST", "", {"text": "Bon pour accord"})) == ["Bon pour accord"]  # written over it


@pytest.mark.parametrize("content", DAMAGED + [b'{"font": "helv", "size": 900, "color": "#000000"}',
                                               b'{"font": "helv", "size": 12}',
                                               b'{"font": 3, "size": 12, "color": "#000000"}'], ids=_short)
def test_a_damaged_style_reads_as_none_and_leaves_the_mentions_intact(api, store, content):
    api("POST", "", {"text": "Lu et approuvé"})
    (store.parent / "style_texte.json").write_bytes(content)
    assert api("GET", "/style").json() == {"style": None}
    assert _texts(api("GET")) == ["Lu et approuvé"]
    assert api("PUT", "/style", {"font": "helv", "size": 11, "color": "#000000"}).json()["style"]["size"] == 11.0


def test_a_damaged_store_is_read_as_what_is_still_right(api, store):
    store.parent.mkdir(parents=True, exist_ok=True)
    store.write_text("{broken", encoding="utf-8")
    assert api("GET").json()["mentions"] == []
    store.write_text(json.dumps({"mentions": [{"id": "0a1b2c3d", "text": "Lu et approuvé"}, {"id": "bad", "text": "x"},
                                              {"id": "0a1b2c3d", "text": "double"}, "x", {"id": "11111111", "text": 5}],
                                 "place": ["Paris"]}),
                     encoding="utf-8")
    data = api("GET").json()
    assert data["mentions"] == [{"id": "0a1b2c3d", "text": "Lu et approuvé"}]
    assert data["place"] == ""


def test_a_store_that_cannot_be_written_is_refused_without_its_text(api, store):
    # the folder of the preferences is a file: nothing can be written in it
    store.parent.parent.mkdir(parents=True, exist_ok=True)
    store.parent.write_bytes(b"a file, not a folder")
    r = api("POST", "", {"text": "FR76 3000 6000 0112 3456 7890 189"})
    assert r.status_code == 422 and r.json()["error"] == "mentions_write_failed", r.text
    assert "FR76" not in r.text and "3456" not in r.text
    r = api("PUT", "/style", {"font": "helv", "size": 12, "color": "#000000"})
    assert r.status_code == 422 and r.json()["error"] == "mentions_write_failed"


def test_no_mention_text_in_a_refusal(api, store):
    iban = "FR76 3000 6000 0112 3456 7890 189"
    first = api("POST", "", {"text": iban}).json()["mentions"][0]["id"]
    for method, path, body in (("POST", "", {"text": iban + "x" * 200}), ("PUT", "/" + first, {"text": iban + "​1"}),
                               ("PUT", "/deadbeef", {"text": iban}), ("POST", "", {"text": iban, "x": 1})):
        r = api(method, path, body)
        assert r.status_code in (404, 422), r.text
        assert "FR76" not in r.text and "3456" not in r.text, (method, path)


def test_no_token_no_answer(api):
    r = httpx.get(api.server.url + "/api/mentions", timeout=10)
    assert r.status_code in (401, 403)

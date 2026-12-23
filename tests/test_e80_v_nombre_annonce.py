"""Step 80, validator (recipe point 5): the number of characters to take off is one the user can follow.

When the title alone fills the address (200 characters are allowed, an emoji takes twelve
characters of the address), « Raccourcissez-la d'environ N caractères » must not ask for more
characters than the user typed. Nothing is opened: ``liens._open_external`` is replaced.
"""

from __future__ import annotations

import pytest

from app.engine import liens

HEADERS = {"X-Editor-Token": "t80"}


@pytest.fixture
def client(monkeypatch):
    from fastapi.testclient import TestClient

    from app.server import create_app
    monkeypatch.setattr(liens, "_open_external", lambda uri: None)
    return TestClient(create_app(token="t80", port=8080), base_url="http://127.0.0.1:8080", headers=HEADERS)


@pytest.mark.parametrize("infos", [["version", "systeme", "forme", "echelle"], []])
@pytest.mark.parametrize("text", ["", "Bonjour"])
def test_the_number_never_passes_what_was_typed(client, text, infos):
    title = "\U0001f600" * 200
    reply = client.post("/api/remarque/ouvrir", json={"genre": "bug", "titre": title, "texte": text, "infos": infos,
                                                      "echelle": 125, "vers": "mail"})
    assert reply.status_code == 422 and reply.json()["error"] == "remarque_too_long"
    typed = len(title) + len(text)
    assert 0 < reply.json()["over"] <= typed, \
        f"{typed} characters typed, the page asks to take off {reply.json()['over']}"

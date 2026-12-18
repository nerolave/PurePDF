"""Step 47, B06, the home screen: a gesture of the list (« Retirer », « Épingler », « Effacer la
liste ») made while ``recents.json`` cannot be read says so, changes nothing, and names no path.

The refusal is simulated (substitution, declared): the reading of ``recents.json`` by
``pathlib.Path`` raises ``PermissionError`` in the server, which runs in the process of the test.
The engine side is held by tests/test_e47_b06_un_recents_json_momentanement_illisible_lecture.py.
"""

from __future__ import annotations

import json
from pathlib import Path

import httpx
from playwright.sync_api import expect
from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401 - autouse: never the real folder of the preferences


ROWS = "#rc-home .rc-row"
SAID = "La liste des fichiers récents n'a pas pu être lue"


def test_a_gesture_on_a_list_that_cannot_be_read_says_so_and_changes_nothing(make_page, server, tmp_path,
                                                                             _preferences_file, monkeypatch):
    folder = tmp_path / "dossier client"
    folder.mkdir()
    paths = []
    for name in ("alpha.pdf", "beta.pdf"):
        (folder / name).write_bytes(b"%PDF-1.4\n")   # only its presence is asked
        paths.append(str(folder / name))
        got = httpx.post(server.url + "/api/recents/open", json={"path": paths[-1]},
                         headers=server.headers(), timeout=20)
        assert got.status_code == 200
    page = make_page(server)
    expect(page.locator(ROWS)).to_have_count(2)  # precondition: the list is shown
    store = _preferences_file.parent / "recents.json"
    written = store.read_bytes()

    real = Path.read_bytes

    def refused(self, *args, **kwargs):
        if self == store:
            raise PermissionError(13, "The process cannot access the file", str(self))
        return real(self, *args, **kwargs)

    monkeypatch.setattr(Path, "read_bytes", refused)
    page.locator(ROWS).first.locator(".rc-remove").click()
    said = page.locator(".message.error").filter(has_text=SAID)
    expect(said).to_have_count(1)
    text = said.inner_text()
    assert "dossier client" not in text and "alpha" not in text and "beta" not in text, text
    expect(page.locator(ROWS)).to_have_count(2)
    # only the reading is given back: monkeypatch.undo() would also drop EDITEUR_PDF_PREFERENCES of the
    # autouse fixture and point any later call at the real folder of the user
    monkeypatch.setattr(Path, "read_bytes", real)
    assert store.read_bytes() == written
    assert [e["path"] for e in json.loads(written)["recents"]] == [paths[1], paths[0]]

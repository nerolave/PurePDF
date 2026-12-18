"""Step 67, points 5 and 6: app/routes/fenetre.py keeps the panes and the window.

The route of the panes (GET /api/fenetre, PUT /api/fenetre/volets), the window written at the
closing and read at the launch (read_window, write_window), and its place on the screens plugged
now (place): a place on a screen unplugged since goes to the primary screen.
"""

from __future__ import annotations

import json

import httpx
import pytest

from app.routes import fenetre


@pytest.fixture
def prefs_file(tmp_path, monkeypatch):
    target = tmp_path / "sub" / "preferences.json"
    monkeypatch.setenv("EDITEUR_PDF_PREFERENCES", str(target))
    return target


@pytest.fixture
def api(make_server, prefs_file):
    server = make_server()

    def call(method, path, body=None):
        kwargs = {"timeout": 10, "headers": server.headers()}
        if body is not None:
            kwargs["content"] = json.dumps(body).encode()
            kwargs["headers"] = {**server.headers(), "Content-Type": "application/json"}
        return httpx.request(method, server.url + path, **kwargs)

    return call


def test_both_panes_open_without_a_file(api, prefs_file):
    answer = api("GET", "/api/fenetre")
    assert answer.status_code == 200
    assert answer.json() == {"volets": {"gauche": "ouvert", "droite": "ouvert"}}
    assert not (prefs_file.parent / "fenetre.json").exists()


def test_a_pane_folded_is_kept_and_the_other_stays(api, prefs_file):
    assert api("PUT", "/api/fenetre/volets", {"gauche": "replie"}).json() == {
        "volets": {"gauche": "replie", "droite": "ouvert"}}
    assert api("POST", "/api/fenetre/volets", {"droite": "replie"}).json() == {
        "volets": {"gauche": "replie", "droite": "replie"}}
    assert api("GET", "/api/fenetre").json()["volets"] == {"gauche": "replie", "droite": "replie"}
    stored = json.loads((prefs_file.parent / "fenetre.json").read_text(encoding="utf-8"))
    assert stored["volets"] == {"gauche": "replie", "droite": "replie"}


@pytest.mark.parametrize("body", [{}, {"haut": "replie"}, {"gauche": "ferme"}, {"gauche": True}, [1], "x", None])
def test_a_bad_body_is_refused_without_500(api, body):
    answer = api("PUT", "/api/fenetre/volets", body if body is not None else None)
    assert answer.status_code == 422
    assert answer.json()["error"] == "fenetre_bad_request"


def test_an_unreadable_file_gives_the_defaults(api, prefs_file):
    prefs_file.parent.mkdir(parents=True)
    (prefs_file.parent / "fenetre.json").write_text("{" * 5000, encoding="utf-8")
    assert api("GET", "/api/fenetre").json()["volets"] == {"gauche": "ouvert", "droite": "ouvert"}
    assert fenetre.read_window() is None


def test_the_window_is_written_and_read_back_beside_the_panes(prefs_file):
    fenetre._save({"volets": {"gauche": "replie", "droite": "ouvert"}})
    fenetre.write_window({"x": -1700, "y": 40, "largeur": 1500, "hauteur": 900, "etat": "agrandie"})
    assert fenetre.read_window() == {"x": -1700, "y": 40, "largeur": 1500, "hauteur": 900, "etat": "agrandie"}
    assert fenetre.read_panes() == {"gauche": "replie", "droite": "ouvert"}


@pytest.mark.parametrize("geometry", [
    {"x": 0, "y": 0, "largeur": 100, "hauteur": 900, "etat": "normale"},      # under the min size
    {"x": 0, "y": 0, "largeur": 1200, "hauteur": 900, "etat": "icone"},       # unknown state
    {"x": "0", "y": 0, "largeur": 1200, "hauteur": 900, "etat": "normale"},   # not a number
    {"x": 10**9, "y": 0, "largeur": 1200, "hauteur": 900, "etat": "normale"},  # no screen is that far
])
def test_a_bad_window_is_never_read_back(prefs_file, geometry):
    prefs_file.parent.mkdir(parents=True)
    (prefs_file.parent / "fenetre.json").write_text(json.dumps({"fenetre": geometry}), encoding="utf-8")
    assert fenetre.read_window() is None


PRIMARY = (0, 0, 1920, 1040)
LEFT = (-1600, 100, 1600, 860)


def _kept(x, y, w=1280, h=860):
    return {"x": x, "y": y, "largeur": w, "hauteur": h, "etat": "normale"}


def test_a_window_on_a_plugged_screen_keeps_its_place():
    assert fenetre.place(_kept(200, 50), [PRIMARY, LEFT], PRIMARY) == (200, 50, 1280, 860)
    assert fenetre.place(_kept(-1500, 150), [PRIMARY, LEFT], PRIMARY) == (-1500, 150, 1280, 860)


def test_a_window_of_an_unplugged_screen_goes_to_the_primary_screen():
    # it was on the screen of the left, unplugged since: centred on the primary one
    assert fenetre.place(_kept(-1500, 150), [PRIMARY], PRIMARY) == ((1920 - 1280) // 2, (1040 - 860) // 2, 1280, 860)


def test_a_title_bar_out_of_every_screen_goes_to_the_primary_screen():
    # the body shows but the title bar is above the top edge: no way to drag it
    x, y, w, h = fenetre.place(_kept(200, -500), [PRIMARY], PRIMARY)
    assert (x, y) == ((1920 - 1280) // 2, (1040 - 860) // 2)


def test_a_window_larger_than_its_screen_is_cut_to_it():
    assert fenetre.place(_kept(-1590, 110, 2500, 1400), [PRIMARY, LEFT], PRIMARY) == (-1590, 110, 1600, 860)
    assert fenetre.place(_kept(5000, 0, 2500, 1400), [PRIMARY], PRIMARY) == (0, 0, 1920, 1040)

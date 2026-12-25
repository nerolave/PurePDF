"""Step 77, defect B14: outside the Windows executable installed by its installer (Python kit,
Mac edition, launch from the repository), the section « Confidentialité » of « À propos » showed
the line « Recherche de mise à jour : une fois par jour… La case « Rechercher les mises à jour
chaque jour », ci-dessus, la coupe. », while the search and its box exist only in the installed
executable (``app.mise_a_jour.update_available()``).

Expected: that line appears only where ``update_available()`` is true. Elsewhere the section keeps
the list it had before step 77, which says no update is searched online.
"""

from __future__ import annotations

import sys

import httpx
import pytest

from app import mise_a_jour, versions

UPDATE_LINE = "Recherche de mise à jour"
BEFORE_STEP_77 = [
    "Tout reste sur ce PC : les PDF ne quittent l'ordinateur que vers le dossier partagé ou le NAS où vous les ouvrez ou les enregistrez vous-même.",
    "L'interface passe par un serveur local, joignable seulement depuis ce PC (adresse 127.0.0.1).",
    "Aucune donnée n'est envoyée sur Internet.",
    "Aucune recherche de mise à jour en ligne : l'historique ci-dessus est local.",
]


@pytest.fixture
def kit(monkeypatch):
    """The Python kit: not frozen, the source of production."""
    monkeypatch.delattr(sys, "frozen", raising=False)
    monkeypatch.setattr(mise_a_jour, "SOURCE", mise_a_jour.PRODUCTION)
    assert not mise_a_jour.update_available()


@pytest.fixture
def installed(monkeypatch, tmp_path):
    """The installed Windows executable: frozen, Windows, unins000.exe beside it."""
    exe = tmp_path / "PurePDF.exe"
    exe.write_bytes(b"")
    (tmp_path / "unins000.exe").write_bytes(b"")
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(sys, "executable", str(exe))
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(mise_a_jour, "SOURCE", mise_a_jour.PRODUCTION)
    assert mise_a_jour.update_available()


def test_the_kit_keeps_the_privacy_of_before_the_step(kit):
    privacy = versions.about()["privacy"]
    assert privacy == BEFORE_STEP_77 + [versions.AI_PRIVACY]   # step 99: the optional readers
    assert not any(line.startswith(UPDATE_LINE) for line in privacy)
    assert "Rechercher les mises à jour chaque jour" not in " ".join(privacy)


def test_the_route_of_the_kit_says_no_search(kit, make_server):
    server = make_server()
    r = httpx.get(server.url + "/api/apropos", headers=server.headers(), timeout=10)
    assert r.status_code == 200
    assert r.json()["privacy"] == BEFORE_STEP_77 + [versions.AI_PRIVACY]


def test_the_installed_executable_names_the_daily_search(installed):
    privacy = versions.about()["privacy"]
    assert privacy[:3] == BEFORE_STEP_77[:3]
    assert privacy[3].startswith(UPDATE_LINE)
    assert "Rechercher les mises à jour chaque jour" in privacy[3]
    assert BEFORE_STEP_77[3] not in privacy
    assert privacy[4:] == [versions.AI_PRIVACY]


def test_outside_windows_the_readers_are_not_named(kit, monkeypatch):
    monkeypatch.setattr(sys, "platform", "darwin")
    assert versions.about()["privacy"] == BEFORE_STEP_77


def test_a_source_of_the_tests_names_the_daily_search(monkeypatch):
    monkeypatch.setattr(mise_a_jour, "SOURCE", mise_a_jour.Source())
    assert mise_a_jour.update_available()
    assert versions.about()["privacy"][3].startswith(UPDATE_LINE)

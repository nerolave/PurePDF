"""Step 77, defect B06 (arbiter, tour 1): the Python kit and the Mac edition are offered the
installer of the Windows executable.

The search, the download and the installation lived in every edition: the kit, run from its
sources, read latest.json, offered « Mettre à jour », then started PurePDF-Setup_vX.exe, which
installs the executable beside a kit left in its version; on a Mac, « Installer maintenant »
would start a Windows installer.

Expected: the update exists only in the Windows executable installed by its installer
(``sys.frozen``, Windows, ``unins000.exe`` of Inno Setup beside it). Elsewhere: no network call,
neither point nor box, and the page is told so (``available`` false), whatever the environment
says. The tests of the step keep their way to the whole path outside the executable: a source of
their own, put in place in the same process (``mise_a_jour.SOURCE``), never an environment
variable.
"""

from __future__ import annotations

import socket
import sys
import uuid

import pytest
from fastapi.testclient import TestClient

from app import mise_a_jour


@pytest.fixture
def no_network(monkeypatch):
    """Every attempt at the network is recorded and refused."""
    opened = []

    def refuse(*args, **kwargs):
        opened.append(args)
        raise OSError("no network in this test")

    monkeypatch.setattr(socket, "create_connection", refuse)
    monkeypatch.setattr(socket, "getaddrinfo", refuse)
    return opened


@pytest.fixture
def kit(monkeypatch):
    """The Python kit as the user runs it: not frozen, the preferences of the user (the variable
    of the tests removed, so that only the edition decides), the source of production."""
    monkeypatch.delattr(sys, "frozen", raising=False)
    monkeypatch.setattr(mise_a_jour, "SOURCE", mise_a_jour.PRODUCTION)
    monkeypatch.setattr(mise_a_jour, "PROCESS", mise_a_jour._Process())
    folder = mise_a_jour.folder()
    monkeypatch.delenv("EDITEUR_PDF_PREFERENCES")
    monkeypatch.setattr(mise_a_jour, "folder", lambda: folder)
    return folder


def available(source):
    """``mise_a_jour.update_available``; before the fix, every edition had the update."""
    return getattr(mise_a_jour, "update_available", lambda s: True)(source)


def wait_idle():
    for thread in [t for t in __import__("threading").enumerate() if t.name.startswith("update-")]:
        thread.join(15)


def test_the_kit_reads_nothing_and_shows_nothing(kit, no_network):
    assert not mise_a_jour.start_auto()
    assert not mise_a_jour.start_search()
    assert not mise_a_jour.start_download()
    wait_idle()
    assert no_network == [], f"the kit tried the network: {no_network[:3]}"
    state = mise_a_jour.status()
    assert state.get("available") is False
    assert state["phase"] == "rien" and state["shown"] is False and state["release"] is None
    assert not mise_a_jour.install_after_closing(launch=lambda args: pytest.fail(f"installer started: {args}"))


def test_the_routes_of_the_kit_say_the_update_is_absent_and_call_nothing(kit, no_network):
    from app.server import create_app

    token = uuid.uuid4().hex
    client = TestClient(create_app(token=token, port=8000), base_url="http://127.0.0.1:8000")
    h = {"X-Editor-Token": token}
    assert client.post("/api/mise-a-jour/auto", headers=h, json={}).json().get("available") is False
    assert client.post("/api/mise-a-jour/rechercher", headers=h, json={}).json().get("available") is False
    assert client.post("/api/mise-a-jour/telecharger", headers=h, json={}).json().get("available") is False
    wait_idle()
    assert no_network == [], f"the kit tried the network: {no_network[:3]}"


@pytest.mark.parametrize("platform, frozen, uninstaller, expected", [
    ("win32", True, True, True),       # the executable installed on Windows
    ("win32", True, False, False),     # an executable folder copied, not installed
    ("win32", False, True, False),     # the kit, run from its sources
    ("darwin", True, True, False),     # the Mac edition
    ("linux", False, False, False),
])
def test_only_the_installed_windows_executable_has_the_update(monkeypatch, tmp_path, platform, frozen,
                                                             uninstaller, expected):
    exe = tmp_path / "PurePDF.exe"
    exe.write_bytes(b"")
    if uninstaller:
        (tmp_path / "unins000.exe").write_bytes(b"")
    monkeypatch.setattr(sys, "platform", platform)
    monkeypatch.setattr(sys, "executable", str(exe))
    if frozen:
        monkeypatch.setattr(sys, "frozen", True, raising=False)
    else:
        monkeypatch.delattr(sys, "frozen", raising=False)
    monkeypatch.delenv("EDITEUR_PDF_PREFERENCES")
    assert available(mise_a_jour.PRODUCTION) is expected
    assert mise_a_jour.network_allowed(mise_a_jour.PRODUCTION) is expected
    # a source put in place by a test of the same process keeps the whole path, in any edition
    assert available(mise_a_jour.Source(base_url="https://127.0.0.1:1/x/")) is True


def test_no_variable_of_the_environment_opens_the_update_in_the_kit(kit, monkeypatch):
    for name in ("EDITEUR_PDF_TEST_EXE", "EDITOR_TEST_REAL_WINDOW", "EDITEUR_PDF_MISE_A_JOUR", "PUREPDF_UPDATE"):
        monkeypatch.setenv(name, "1")
    assert available(mise_a_jour.PRODUCTION) is False
    assert mise_a_jour.network_allowed(mise_a_jour.PRODUCTION) is False

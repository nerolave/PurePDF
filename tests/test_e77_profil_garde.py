"""Step 77, recette point 9: an update keeps the profile of the user.

PROFILE is a profile written by PurePDF 1.42, the version before this step: its files were made by
the routes of 1.42 (theme, options, two mentions, a kept signature drawn, one recent file), then
copied here byte for byte, lock files included. The recent file names a neutral path instead of the
temporary one of the writing; nothing else was changed. The test lays it in the folder of the
preferences, runs the whole update (reading, download, installation asked, closing, new version in
place) against a local HTTPS server, and proves that every file is still there, unchanged, and read
back by the routes. The installer itself (Inno Setup) is read: no line of it deletes anything under
the folder of the user.
"""

from __future__ import annotations

import base64
import os
import re
import time
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import mise_a_jour
from test_e77_outils import Server, installer_bytes, publish, source

ROOT = Path(__file__).resolve().parents[1]
NEXT = "99.1"

PROFILE = {
    "preferences.json": b'{"theme": "sombre"}',
    "options.json": b'{"accent": "bleu-electrique", "fond": "graphite", "fond_clair": "papier", '
                    b'"reglages": {"rouvrir_session": false, "secours_intervalle": 60}}',
    "options.lock": b"",
    "mentions.json": '{"mentions": [{"id": "b225794b", "text": "Lu et approuvé"}, {"id": "61631ea8", '
                     '"text": "Bon pour accord"}], "place": ""}'.encode("utf-8"),
    "mentions.json.lock": b"",
    "recents.json": b'{"recents": [{"path": "C:\\\\Users\\\\Public\\\\Documents\\\\contrat.pdf", '
                    b'"opened": "2026-12-17T23:57:05", "pinned": false}], "session": [], "previous": []}',
    "recents.lock": b"",
    "signature_gardee.json": b'{"kind": "draw", "width": 120.0, "height": 48.0, "format": "png"}',
    "signature_gardee.json.lock": b"",
    "signature_gardee.png": base64.b64decode(
        "iVBORw0KGgoAAAANSUhEUgAAACgAAAAQCAYAAABk1z2tAAAACXBIWXMAAA7EAAAOxAGVKw4bAAAAJElEQVR4nGNgGAWjYBSMglGA"
        "AkREAv4PJB5o/4+CUTAKRhwAAADDLuGQ3KztAAAAAElFTkSuQmCC"),
}


@pytest.fixture(autouse=True)
def _fresh_process(monkeypatch):
    monkeypatch.setattr(mise_a_jour, "PROCESS", mise_a_jour._Process())
    yield


def wait_for(condition, timeout=15.0):
    deadline = time.monotonic() + timeout
    while not condition():
        assert time.monotonic() < deadline, "the condition was not reached in time"
        time.sleep(0.02)


def lay_profile() -> Path:
    folder = Path(os.environ["EDITEUR_PDF_PREFERENCES"]).parent
    folder.mkdir(parents=True, exist_ok=True)
    for name, raw in PROFILE.items():
        (folder / name).write_bytes(raw)
    return folder


def assert_profile_kept(folder: Path):
    for name, raw in PROFILE.items():
        assert (folder / name).read_bytes() == raw, name


def test_an_update_keeps_every_file_of_the_profile(tmp_path, monkeypatch):
    folder = lay_profile()
    assert mise_a_jour.folder() == folder, "the update keeps its state in the same folder"
    github = Server(tmp_path / "tls")
    try:
        src = source(github)
        monkeypatch.setattr(mise_a_jour, "SOURCE", src)
        publish(github, NEXT, installer_bytes())
        # the reading of the day, the download, « Installer à la fermeture »
        assert mise_a_jour.start_auto(src)
        wait_for(lambda: not mise_a_jour.PROCESS.searching)
        assert mise_a_jour.start_download(src)
        wait_for(lambda: mise_a_jour.PROCESS.download is None)
        assert mise_a_jour.ask_install("fermeture")
        mise_a_jour.tell_documents([r"C:\Users\Public\Documents\contrat.pdf"])
        assert_profile_kept(folder)
        # the window closes: the installer starts
        started = []
        assert mise_a_jour.install_after_closing(src, launch=started.append)
        assert len(started) == 1
        assert_profile_kept(folder)
        # the new version in place: it opens the documents again, and its installer goes
        monkeypatch.setattr(mise_a_jour, "__version__", NEXT)
        assert mise_a_jour.take_reopen() == [r"C:\Users\Public\Documents\contrat.pdf"]
        assert mise_a_jour.status(src)["phase"] == "rien"
        assert not any(mise_a_jour.download_folder().iterdir())
    finally:
        github.close()
    assert_profile_kept(folder)
    added = {p.relative_to(folder).as_posix() for p in folder.rglob("*")} - set(PROFILE)
    assert added <= {"mise_a_jour.json", "mise_a_jour.lock", "mise-a-jour"}, added

    # every file is read back as before by the routes of the application
    from app.server import create_app

    token = uuid.uuid4().hex
    client = TestClient(create_app(token=token, port=8000), base_url="http://127.0.0.1:8000")
    h = {"X-Editor-Token": token}
    assert client.get("/api/preferences", headers=h).json()["theme"] == "sombre"
    options = client.get("/api/options", headers=h).json()
    assert (options["accent"], options["fond"], options["fond_clair"]) == ("bleu-electrique", "graphite", "papier")
    reglages = client.get("/api/options/reglages", headers=h).json()
    assert reglages["rouvrir_session"] is False and reglages["secours_intervalle"] == 60
    mentions = client.get("/api/mentions", headers=h).json()
    assert [m["text"] for m in mentions["mentions"]] == ["Lu et approuvé", "Bon pour accord"]
    recents = client.get("/api/recents", headers=h).json()
    assert [r["path"] for r in recents["recents"]] == [r"C:\Users\Public\Documents\contrat.pdf"]
    kept = client.get("/api/signature-gardee", headers=h)
    assert kept.status_code == 200 and kept.json()
    listed = client.get("/api/signature-gardee/liste", headers=h).json()
    assert "draw" in str(listed)
    assert_profile_kept(folder)


def _sections(text: str) -> dict[str, list[str]]:
    sections, name = {}, None
    for line in text.splitlines():
        stripped = line.strip()
        if re.fullmatch(r"\[[A-Za-z]+\]", stripped):
            name = stripped[1:-1]
            sections.setdefault(name, [])
        elif name and stripped and not stripped.startswith(";"):
            sections[name].append(stripped)
    return sections


USER_FOLDERS = re.compile(r"\{(userappdata|localappdata|commonappdata|userdocs|app\\\.\.)\}|EditeurPDF\\|"
                          r"PurePDF-signature|APPDATA", re.IGNORECASE)


# step 99-moteur: the optional models downloaded by the application, nothing the user made; at the
# uninstallation only, this folder and never its parent, which holds the rest of the profile
MODELS = r'Type: filesandordirs; Name: "{localappdata}\EditeurPDF\ia"'


def test_the_installer_deletes_nothing_in_the_folders_of_the_user():
    sections = _sections((ROOT / "packaging" / "EditeurPDF.iss").read_text(encoding="utf-8-sig"))
    for name in ("InstallDelete", "UninstallDelete"):
        for line in sections.get(name, []):
            if name == "UninstallDelete" and line == MODELS:
                continue
            target = re.search(r'Name:\s*"([^"]*)"', line).group(1)
            assert target.startswith(("{app}\\", "{userprograms}\\", "{userdesktop}\\")), line
            assert not USER_FOLDERS.search(target), line
    code = "\n".join(sections.get("Code", []))
    for call in re.findall(r"\b(DelTree|DeleteFile|RemoveDir|DelayDeleteFile)\s*\(([^;]*)", code):
        assert not USER_FOLDERS.search(call[1]), call
    assert "uninsdeletekey" not in "\n".join(line for line in sections.get("Dirs", []))


def test_the_identifiers_of_the_installation_stay_those_of_the_former_versions():
    """AppId, the folder of the application and the ProgId do not change: an update is an
    installation over the former one, which keeps its place and its associations (values of 1.42)."""
    text = (ROOT / "packaging" / "EditeurPDF.iss").read_text(encoding="utf-8-sig")
    lines = [line.strip() for line in text.splitlines()]
    for kept in ("AppId={{421E5A90-CD77-483C-B629-9BB67F621519}", "DefaultDirName={autopf}\\PurePDF",
                 "UsePreviousAppDir=yes"):
        assert kept in lines, kept
    assert sum('Subkey: "Software\\Classes\\EditeurPDF.Document' in line for line in lines) == 3

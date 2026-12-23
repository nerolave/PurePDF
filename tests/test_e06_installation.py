"""Step 06, points 19 (tessdata and fingerprint of the build), 22 (installer and
uninstaller), 23 and 24 (guide and licences), and the launcher of B04.

B04 (decision of the human, 2026-11-14): Windows blocks the unsigned EditeurPDF.exe
on this PC, so the editor is installed as ``.venv\\Scripts\\pythonw.exe -m app``
(shortcut) and ``pythonw.exe packaging\\launcher.py "%1"`` ("Open with").

The PowerShell scripts run on a fake repository root, a fake shortcut folder
(tmp_path) and a fake registry root ``HKCU:\\Software\\EditeurPDF-Essai-<random>\\Classes``,
removed at the end: never the real desktop nor ``HKCU\\Software\\Classes``.
"""

from __future__ import annotations

import importlib.util
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import winreg
from importlib import metadata
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PACKAGING = ROOT / "packaging"
GUIDE = ROOT / "docs" / "guide.md"
PROGID = "EditeurPDF.Document"

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Windows only")


def _load(name: str):
    spec = importlib.util.spec_from_file_location(f"e06_{name}", PACKAGING / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


build = _load("build")
licences = _load("licences")
launcher = _load("launcher")


# ---- point 19: tessdata and fingerprint ------------------------------------------

def _tessdata(folder: Path) -> Path:
    folder.mkdir(parents=True)
    for name in ("fra.traineddata", "eng.traineddata"):
        (folder / name).write_bytes(b"x")
    return folder


def test_tessdata_order_option_then_variable_then_parents(tmp_path):
    start = tmp_path / "a" / "packaging"
    start.mkdir(parents=True)
    above = _tessdata(tmp_path / "tessdata")
    option = _tessdata(tmp_path / "opt")
    env = _tessdata(tmp_path / "env")
    half = tmp_path / "half"
    half.mkdir()
    (half / "fra.traineddata").write_bytes(b"x")
    assert build.find_tessdata(str(option), str(env), start) == option.resolve()
    assert build.find_tessdata(None, str(env), start) == env.resolve()
    assert build.find_tessdata(str(half), None, start) == above.resolve()


def test_build_fails_and_says_so_without_tessdata(tmp_path):
    start = tmp_path / "packaging"
    start.mkdir()
    with pytest.raises(build.BuildError, match="fra.traineddata and eng.traineddata"):
        build.find_tessdata(None, None, start)


def test_build_refuses_a_folder_that_is_not_a_previous_build(tmp_path):
    other = tmp_path / "mine"
    other.mkdir()
    (other / "keep.txt").write_text("data")
    with pytest.raises(build.BuildError, match=r"holds no PurePDF_v\*\.exe nor EditeurPDF\*\.exe"):
        build.build(other, tmp_path)
    assert (other / "keep.txt").read_text() == "data"


def test_fingerprint_follows_the_sources_only(tmp_path):
    for top in ("app", "packaging", "requirements"):
        (tmp_path / top).mkdir()
        (tmp_path / top / "f.py").write_text(top)
    first = build.fingerprint(tmp_path)
    (tmp_path / "app" / "__pycache__").mkdir()
    (tmp_path / "app" / "__pycache__" / "f.cpython-312.pyc").write_bytes(b"x")
    (tmp_path / "packaging" / "dist").mkdir()
    (tmp_path / "packaging" / "dist" / "EditeurPDF.exe").write_bytes(b"x")
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "guide.md").write_text("x")
    assert build.fingerprint(tmp_path) == first
    (tmp_path / "app" / "f.py").write_text("changed")
    assert build.fingerprint(tmp_path) != first


# ---- B04: deterministic build, refusal by Windows, no salt ---------------------------

@pytest.fixture
def fake_pyinstaller(tmp_path, monkeypatch):
    """build.build() with PyInstaller and the launch replaced."""
    calls = {"env": None, "started": [], "refuse": False}

    def run(cmd, check, cwd, env):
        calls["env"] = env
        staging = Path(cmd[cmd.index("--distpath") + 1]) / build.NAME
        staging.mkdir(parents=True)
        (staging / build.EXE).write_bytes(b"exe")

    def try_start(exe):
        calls["started"].append(exe)
        if calls["refuse"]:
            raise build.RefusedError("[WinError 4551]")

    monkeypatch.setattr(build.subprocess, "run", run)
    monkeypatch.setattr(build, "try_start", try_start)
    calls["tessdata"] = _tessdata(tmp_path / "tessdata")
    calls["dist"] = tmp_path / "out" / build.NAME
    return calls


def test_build_fixes_the_time_stamp_and_marks_a_build_windows_lets_run(fake_pyinstaller):
    dist = build.build(fake_pyinstaller["dist"], fake_pyinstaller["tessdata"])
    env = fake_pyinstaller["env"]
    assert env["SOURCE_DATE_EPOCH"] == build.BUILD_EPOCH
    assert fake_pyinstaller["started"] == [dist / build.EXE]
    assert (dist / build.FINGERPRINT_FILE).is_file()


def test_refused_build_points_to_the_launcher_and_is_not_marked_built(fake_pyinstaller):
    fake_pyinstaller["refuse"] = True
    with pytest.raises(build.RefusedError) as caught:
        build.build(fake_pyinstaller["dist"], fake_pyinstaller["tessdata"])
    message = str(caught.value)
    assert "Contrôle intelligent des applications" in message and "sur ce PC" in message
    assert "autre PC" in message and "lanceur" in message and "installer.ps1" in message
    # The part of the guide it names exists.
    part = re.search(r"partie « ([^»]+) »", message).group(1)
    assert f"## {part}\n" in GUIDE.read_text(encoding="utf-8").replace("\r\n", "\n")
    # No way around the control is offered: no salt, no new build.
    assert not re.search(r"\bsel\b|--sel|reconstru|relance", message, re.I), message
    assert not (fake_pyinstaller["dist"] / build.FINGERPRINT_FILE).exists()


def test_main_exit_code_of_a_refusal_and_no_salt_option(monkeypatch, capsys):
    def refused(dist, tessdata):
        raise build.RefusedError("refusé")

    monkeypatch.setattr(build, "build", refused)
    monkeypatch.setattr(build, "find_tessdata", lambda option, env: Path("."))
    assert build.main([]) == build.REFUSED_EXIT
    assert "refusé" in capsys.readouterr().err
    with pytest.raises(SystemExit) as caught:
        build.main(["--sel", "12"])
    assert caught.value.code == 2


def test_no_salt_is_left_in_the_packaging():
    assert not (PACKAGING / "sel.txt").exists()
    for name in ("build.py", "EditeurPDF.spec", "launcher.py"):
        text = (PACKAGING / name).read_text(encoding="utf-8")
        assert not re.search(r"\bsalt\b|EDITEUR_PDF_SEL|sel\.txt", text, re.I), name
    spec = (PACKAGING / "EditeurPDF.spec").read_text(encoding="utf-8")
    # the version resource (commit 9f6453b) is read from app/__init__.py only: no salt, no time, no random
    if re.search(r"versioninfo", spec, re.I):
        assert 'ROOT / "app" / "__init__.py"' in spec, "the version resource does not come from app/__init__.py"
        assert not re.search(r"\b(random|secrets|uuid|time\.time|datetime)\b", spec), "the version is not fixed"
    assert "append_pkg=False" in spec and '"launcher.py"' in spec


# ---- B04: packaging/launcher.py ------------------------------------------------------

@pytest.fixture
def clean_launcher(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "path", list(sys.path))
    monkeypatch.chdir(tmp_path)  # restored at the end, whatever _prepare does
    return tmp_path


def test_launcher_puts_the_root_first_and_as_working_folder(clean_launcher, monkeypatch):
    monkeypatch.setattr(sys, "argv", ["launcher.py", "sous dossier\\doc é.pdf"])
    launcher._prepare()
    assert sys.path[0] == str(ROOT)
    assert Path.cwd() == ROOT
    # The relative PDF is the one of the folder it was given in.
    assert sys.argv[1:] == [str(clean_launcher / "sous dossier" / "doc é.pdf")]


def test_launcher_leaves_the_serve_option_and_a_frozen_bundle(clean_launcher, monkeypatch):
    monkeypatch.setattr(sys, "argv", ["launcher.py", "--serve", "0"])
    launcher._prepare()
    assert sys.argv[1:] == ["--serve", "0"]
    monkeypatch.setattr(sys, "argv", ["EditeurPDF.exe", "doc.pdf"])
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    before = list(sys.path)
    monkeypatch.chdir(clean_launcher)
    launcher._prepare()
    assert sys.argv[1:] == ["doc.pdf"] and sys.path == before and Path.cwd() == clean_launcher


# ---- point 22: installer and uninstaller -------------------------------------------

def _run(script: str, *args: str, folder: Path = PACKAGING) -> subprocess.CompletedProcess:
    return subprocess.run(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass",
                           "-File", str(folder / script), *args],
                          capture_output=True, text=True, encoding="utf-8", errors="replace",
                          timeout=120)


def _delete_tree(root, path: str) -> None:
    try:
        key = winreg.OpenKey(root, path, 0, winreg.KEY_ALL_ACCESS)
    except FileNotFoundError:
        return
    with key:
        while True:
            try:
                child = winreg.EnumKey(key, 0)
            except OSError:
                break
            _delete_tree(root, path + "\\" + child)
    winreg.DeleteKey(root, path)


def _exists(path: str) -> bool:
    try:
        winreg.OpenKey(winreg.HKEY_CURRENT_USER, path).Close()
        return True
    except FileNotFoundError:
        return False


def _tree(path: str) -> dict:
    """Every key under ``path`` (relative name) with its values {name: (data, type)}."""
    found = {}

    def walk(relative: str) -> None:
        full = path + ("\\" + relative if relative else "")
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, full) as key:
            subkeys, values, _ = winreg.QueryInfoKey(key)
            found[relative] = {winreg.EnumValue(key, i)[0]: winreg.EnumValue(key, i)[1:]
                               for i in range(values)}
            children = [winreg.EnumKey(key, i) for i in range(subkeys)]
        for child in children:
            walk(relative + "\\" + child if relative else child)

    walk("")
    return found


def _set(path: str, name: str, data: str) -> None:
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, path) as key:
        winreg.SetValueEx(key, name, 0, winreg.REG_SZ, data)


def _shortcut(link: Path) -> dict:
    command = ("[Console]::OutputEncoding = [Text.Encoding]::UTF8; "
               "$s = (New-Object -ComObject WScript.Shell).CreateShortcut($env:E06_LINK); "
               "@{target=$s.TargetPath; args=$s.Arguments; workdir=$s.WorkingDirectory; "
               "icon=$s.IconLocation} | ConvertTo-Json")
    out = subprocess.run(["powershell.exe", "-NoProfile", "-Command", command],
                         capture_output=True, text=True, encoding="utf-8", timeout=60,
                         env={**os.environ, "E06_LINK": str(link)})
    return json.loads(out.stdout)


def _fake_root(folder: Path) -> tuple[Path, Path]:
    """A fake repository root (space and accent in its path) and its fake pythonw.exe."""
    (folder / "app").mkdir(parents=True)
    (folder / "app" / "__main__.py").write_text("")
    (folder / "packaging").mkdir()
    (folder / "packaging" / "launcher.py").write_text("")
    python = folder / ".venv" / "Scripts" / "pythonw.exe"
    python.parent.mkdir(parents=True)
    python.write_bytes(b"MZ")
    return folder, python


@pytest.fixture
def fake_install(tmp_path):
    """A fake root and Python, desktop and registry root, and the arguments naming them."""
    root, python = _fake_root(tmp_path / "Éditeur dépôt")
    desk = tmp_path / "Bureau factice"
    desk.mkdir()
    base = "Software\\EditeurPDF-Essai-" + secrets.token_hex(6)
    classes = base + "\\Classes"
    winreg.CreateKey(winreg.HKEY_CURRENT_USER, classes).Close()
    try:
        yield {"root": root, "python": python, "desk": desk, "classes": classes,
               "args": ["-Racine", str(root), "-Python", str(python), "-Bureau", str(desk),
                        "-RacineRegistre", "HKCU:\\" + classes]}
    finally:
        _delete_tree(winreg.HKEY_CURRENT_USER, base)
    assert not _exists(base)


def _expected_entries(root: Path, python: Path) -> dict:
    command = f'"{python}" "{root / "packaging" / "launcher.py"}" "%1"'
    return {
        PROGID: {"": ("PurePDF", winreg.REG_SZ)},
        PROGID + "\\shell": {},
        PROGID + "\\shell\\open": {"FriendlyAppName": ("PurePDF", winreg.REG_SZ)},
        PROGID + "\\shell\\open\\command": {"": (command, winreg.REG_SZ)},
    }


def test_installer_poses_the_launcher_then_uninstaller_removes_exactly_it(fake_install):
    f = fake_install
    # Already there before: a default application of .pdf and another ProgID of "Open with".
    _set(f["classes"] + "\\.pdf", "", "AcroExch.Document.DC")
    _set(f["classes"] + "\\.pdf\\OpenWithProgids", "Autre.Document", "")
    before = _tree(f["classes"])

    done = _run("installer.ps1", *f["args"])
    assert done.returncode == 0, done.stderr

    link = f["desk"] / "PurePDF.lnk"
    assert sorted(p.name for p in f["desk"].iterdir()) == ["PurePDF.lnk"]
    shortcut = _shortcut(link)
    assert {k: shortcut[k] for k in ("target", "args", "workdir")} == {
        "target": str(f["python"]), "args": "-m app", "workdir": str(f["root"])}
    assert "EditeurPDF.ico" not in shortcut["icon"]  # no icon in the repository

    expected = {**before, **_expected_entries(f["root"], f["python"])}
    expected[".pdf\\OpenWithProgids"] = {"Autre.Document": ("", winreg.REG_SZ),
                                         PROGID: ("", winreg.REG_SZ)}
    assert _tree(f["classes"]) == expected  # nothing else written, .pdf default untouched

    done = _run("desinstaller.ps1", *f["args"])
    assert done.returncode == 0, done.stderr
    assert list(f["desk"].iterdir()) == []
    assert _tree(f["classes"]) == before


def test_installer_and_uninstaller_take_their_defaults_from_their_folder(fake_install):
    f = fake_install
    for script in ("installer.ps1", "desinstaller.ps1"):
        shutil.copy2(PACKAGING / script, f["root"] / "packaging" / script)
    args = ["-Bureau", str(f["desk"]), "-RacineRegistre", "HKCU:\\" + f["classes"]]
    done = _run("installer.ps1", *args, folder=f["root"] / "packaging")
    assert done.returncode == 0, done.stderr
    shortcut = _shortcut(f["desk"] / "PurePDF.lnk")
    assert (shortcut["target"], shortcut["args"], shortcut["workdir"]) == (
        str(f["python"]), "-m app", str(f["root"]))
    assert _tree(f["classes"] + "\\" + PROGID) == {
        k.removeprefix(PROGID).lstrip("\\"): v
        for k, v in _expected_entries(f["root"], f["python"]).items()}
    done = _run("desinstaller.ps1", *args, folder=f["root"] / "packaging")
    assert done.returncode == 0, done.stderr
    assert list(f["desk"].iterdir()) == []
    assert _tree(f["classes"]) == {"": {}}


def test_installer_sets_the_icon_when_the_repository_has_one(fake_install):
    f = fake_install
    icon = f["root"] / "packaging" / "EditeurPDF.ico"
    icon.write_bytes(b"\0\0\1\0")
    assert _run("installer.ps1", *f["args"]).returncode == 0
    assert _shortcut(f["desk"] / "PurePDF.lnk")["icon"] == f"{icon},0"
    assert _run("desinstaller.ps1", *f["args"]).returncode == 0
    assert list(f["desk"].iterdir()) == []


def test_uninstaller_keeps_a_shortcut_of_the_same_name_to_another_program(fake_install, tmp_path):
    f = fake_install
    other_root, other_python = _fake_root(tmp_path / "autre")
    elsewhere = ["-Bureau", str(f["desk"]), "-RacineRegistre", "HKCU:\\" + f["classes"] + "\\x"]
    for root, python in ((other_root, other_python), (other_root, f["python"])):
        # Another Python, then the same Python started with other arguments.
        assert _run("installer.ps1", "-Racine", str(root), "-Python", str(python),
                    *elsewhere).returncode == 0
        link = f["desk"] / "PurePDF.lnk"
        if python == f["python"]:
            fix = ("$s = (New-Object -ComObject WScript.Shell).CreateShortcut($env:E06_LINK); "
                   "$s.Arguments = '-m autre'; $s.Save()")
            subprocess.run(["powershell.exe", "-NoProfile", "-Command", fix], check=True,
                           timeout=60, env={**os.environ, "E06_LINK": str(link)})
        done = _run("desinstaller.ps1", *f["args"])
        assert done.returncode == 0, done.stderr
        assert "laissé en place" in done.stdout
        assert _shortcut(link)["target"] == str(python)


def test_uninstaller_removes_the_entries_of_the_version_before_b04(fake_install):
    f = fake_install
    old = f["classes"] + "\\Applications\\EditeurPDF.exe"
    _set(old, "FriendlyAppName", "Éditeur PDF")
    _set(old + "\\shell\\open\\command", "", '"C:\\x\\EditeurPDF.exe" "%1"')
    _set(old + "\\SupportedTypes", ".pdf", "")
    winreg.CreateKey(winreg.HKEY_CURRENT_USER, f["classes"] + "\\.pdf\\OpenWithList\\EditeurPDF.exe").Close()
    winreg.CreateKey(winreg.HKEY_CURRENT_USER, f["classes"] + "\\.pdf\\OpenWithList\\Autre.exe").Close()
    _set(f["classes"] + "\\Applications\\Autre.exe", "FriendlyAppName", "Autre")
    done = _run("desinstaller.ps1", *f["args"])
    assert done.returncode == 0, done.stderr
    assert _tree(f["classes"]) == {
        "": {}, ".pdf": {}, ".pdf\\OpenWithList": {}, ".pdf\\OpenWithList\\Autre.exe": {},
        "Applications": {}, "Applications\\Autre.exe": {"FriendlyAppName": ("Autre", winreg.REG_SZ)}}


@pytest.mark.parametrize("missing", ["python", "root"])
def test_installer_refuses_a_missing_python_or_root(fake_install, missing):
    f = fake_install
    if missing == "python":
        f["python"].unlink()
        expected = "Python introuvable"
    else:
        (f["root"] / "app" / "__main__.py").unlink()
        expected = "Racine du dépôt introuvable"
    done = _run("installer.ps1", *f["args"])
    assert done.returncode != 0
    assert expected in done.stderr + done.stdout
    assert list(f["desk"].iterdir()) == []
    assert _tree(f["classes"]) == {"": {}}


# ---- points 23 and 24: guide and licences --------------------------------------------

def test_guide_gives_the_licences_read_from_the_installed_metadata():
    text = GUIDE.read_text(encoding="utf-8")
    for name in ("pdf2docx", "pymupdf", "pywebview", "pyinstaller"):
        dist = metadata.distribution(name)
        line = f"{dist.metadata['Name']} {dist.version} : {licences.summary(dist)}"
        assert line in text, f"missing in the guide: {line}"
    chapter = text.split("\n## Licences\n", 1)[1].split("\n## ", 1)[0]
    assert "AGPL" in chapter and "logiciel libre" in chapter and "Artifex" in chapter
    assert "github.com/nerolave/PurePDF" in chapter and "usage personnel" not in chapter
    for said in ("logiciel libre", "AGPL 3.0", "LICENSE.txt", "https://github.com/nerolave/PurePDF"):
        assert said in licences.HEADER, said
    assert "usage personnel" not in licences.HEADER
    licence = (ROOT / "LICENSE.txt").read_text(encoding="utf-8")
    assert "GNU AFFERO GENERAL PUBLIC LICENSE" in licence and "Version 3, 19 November 2007" in licence
    assert "Tesseract" in text and "Apache 2.0" in text


def test_guide_gives_the_install_commands_of_the_launcher():
    text = GUIDE.read_text(encoding="utf-8")
    for script in ("installer.ps1", "desinstaller.ps1"):
        assert (f"powershell -NoProfile -ExecutionPolicy Bypass -File packaging\\{script}") in text
    assert "pythonw.exe" in text and "autre PC" in text
    assert not re.search(r"--sel\b|sel\.txt|\bsel\b", text)


def test_guide_names_the_buttons_as_displayed():
    text = GUIDE.read_text(encoding="utf-8")
    static = ROOT / "app" / "static"
    labels = re.findall(r'^\s*tool\("[^"]+", "([^"]+)"', (static / "pages.js").read_text(encoding="utf-8"), re.M)
    for script in static.glob("*.js"):
        labels += re.findall(r'register(?:Tool|Panel)\(\{\s*id: "[^"]+", (?:label|title): "([^"]+)"',
                             script.read_text(encoding="utf-8"))
    # Every button of the bar, the empty screen, the zoom pill and the rail (id btn-...) by its
    # displayed text, or by its aria-label when it shows only an icon or a sign (−, +): step 09
    # put icons inside them. Then the seven tasks of the rail, drawn by core.js (step 13 added
    # « Protection » between « Structure » and « Convertir »).
    bar = []
    for attrs, inner in re.findall(r'<button type="button" (id="btn-[a-z-]+"[^>]*)>(.*?)</button>',
                                   (static / "index.html").read_text(encoding="utf-8"), re.S):
        shown = re.sub(r"<[^>]+>", "", inner).strip()
        aria = re.search(r'aria-label="([^"]+)"', attrs)
        bar.append(shown if re.search(r"\w", shown) else aria and aria.group(1))
    assert len(bar) >= 11 and all(bar), bar
    tasks = re.findall(r'^\s*\{ key: "[a-z]+", label: "([^"]+)"', (static / "core.js").read_text(encoding="utf-8"), re.M)
    assert tasks == ["Pages", "Ajouter", "Annoter", "Corriger", "Formulaire", "Structure", "Protection", "Convertir"], tasks
    labels += bar + tasks
    assert len(labels) >= 36
    missing = [label for label in labels if f"« {label} »" not in text]
    assert not missing, f"buttons not described in the guide: {missing}"


def test_guide_has_no_punctuation_dash():
    text = GUIDE.read_text(encoding="utf-8")
    prose = re.sub(r"```.*?```|`[^`]*`", "", text, flags=re.S)
    assert "—" not in prose and "–" not in prose
    assert not re.search(r"\S - \S", prose)

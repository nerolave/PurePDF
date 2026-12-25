"""Step 14: the offline installer PurePDF-Setup.exe (packaging/EditeurPDF.iss, build.py).

The .iss is read as structured text: its sections, the directives of [Setup], the
entries ``Key: value; ...`` of [Files], [Icons], [Registry] and [Run], and the
functions of [Code]. The compile tests run the real ISCC of Inno Setup 7 on the real
.iss against a small folder made in ``tmp_path``, never against the real build;
PyInstaller and the start check are replaced as in step 06. The installer made here
is never run: it would write shortcuts and the registry of this PC.
"""

from __future__ import annotations

import csv
import hashlib
import importlib.util
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PACKAGING = ROOT / "packaging"
ISS = PACKAGING / "EditeurPDF.iss"
DOCS = ROOT / "docs"
ICON = ROOT / "app" / "EditeurPDF.ico"
DOCUMENT_ICON = ROOT / "app" / "EditeurPDF-document.ico"  # of a PDF file (fix icones)
PROGID = "EditeurPDF.Document"
WEBVIEW2 = r"SOFTWARE\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Windows only")


def _load(name: str):
    spec = importlib.util.spec_from_file_location(f"e14_{name}", PACKAGING / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


build = _load("build")
_app_spec = importlib.util.spec_from_file_location("e14_app", ROOT / "app" / "__init__.py")
_app = importlib.util.module_from_spec(_app_spec)
_app_spec.loader.exec_module(_app)
APP_VERSION = _app.__version__  # app.__version__ of this tree, not of whatever "app" is on sys.path
_REAL_RUN = subprocess.run
try:
    ISCC = build.find_iscc()
except build.BuildError:
    ISCC = None
needs_iscc = pytest.mark.skipif(ISCC is None, reason="ISCC.exe (Inno Setup 7) is not installed on this PC")


# ---- reading the .iss ------------------------------------------------------------------

def _sections() -> dict[str, list[str]]:
    sections: dict[str, list[str]] = {}
    current = None
    for line in ISS.read_text(encoding="utf-8-sig").splitlines():
        header = re.fullmatch(r"\[(\w+)\]", line.strip())
        if header:
            current = header.group(1)
            assert current not in sections, f"section [{current}] twice"
            sections[current] = []
        elif current is not None:
            sections[current].append(line)
    return sections


def _script() -> str:
    """The .iss without its comment lines (``;`` outside [Code], ``{ ... }`` and ``//`` inside)."""
    kept = []
    for line in ISS.read_text(encoding="utf-8-sig").splitlines():
        bare = line.strip()
        if bare.startswith((";", "//")) or re.fullmatch(r"\{[^}]*\}", bare):
            continue
        kept.append(line)
    return "\n".join(kept)


def _setup() -> dict[str, str]:
    directives = {}
    for line in _sections()["Setup"]:
        if line.strip() and not line.lstrip().startswith(";"):
            key, value = line.split("=", 1)
            assert key.strip() not in directives, key
            directives[key.strip()] = value.strip()
    return directives


def _entries(section: str) -> list[dict[str, str]]:
    """Entries of a section such as [Files]: ``Key: "value"; Key: value``."""
    entries = []
    for line in _sections()[section]:
        if not line.strip() or line.lstrip().startswith(";"):
            continue
        entry = {}
        for key, quoted, bare in re.findall(r'(\w+):\s*(?:"((?:[^"]|"")*)"|([^;]*))(?:;|$)', line):
            entry[key] = quoted.replace('""', '"') if quoted or not bare else bare.strip()
        entries.append(entry)
    return entries


def _function(name: str) -> str:
    code = "\n".join(_sections()["Code"])
    found = re.search(rf"^(?:function|procedure) {name}\b.*?^end;", code, re.S | re.M)
    assert found, f"no {name} in [Code]"
    return found.group(0)


# ---- point 1 --------------------------------------------------------------------------

def test_setup_installs_for_the_user_without_rights_in_french_with_a_fixed_id():
    setup = _setup()
    assert setup["PrivilegesRequired"] == "lowest"
    assert "PrivilegesRequiredOverridesAllowed" not in setup  # never the admin mode
    # {autopf} is {userpf} in non administrative mode: %LOCALAPPDATA%\Programs.
    assert setup["DefaultDirName"] == r"{autopf}\PurePDF"
    assert re.fullmatch(r"\{\{[0-9A-F]{8}(-[0-9A-F]{4}){3}-[0-9A-F]{12}\}", setup["AppId"]), setup["AppId"]
    assert setup["AppVersion"] == "{#AppVersion}"
    assert setup["AppName"] == "PurePDF"
    assert (PACKAGING / setup["SetupIconFile"]).resolve() == PACKAGING / "marque" / "installeur.ico"
    languages = _entries("Languages")
    assert languages == [{"Name": "french", "MessagesFile": r"compiler:Languages\French.isl"}]


def test_build_passes_the_version_of_the_app_and_the_folder_to_iscc():
    assert build.app_version() == APP_VERSION
    iss = ISS.read_text(encoding="utf-8-sig")
    assert "#error SourceDir" in iss and "#error AppVersion" in iss  # never compiled without them


# ---- point 2 --------------------------------------------------------------------------

def test_files_pack_the_whole_folder_given_by_build_and_the_icon():
    files = _entries("Files")
    assert len(files) == 3, files
    folder, icon, document_icon = files
    assert folder["Source"] == r"{#SourceDir}\*" and folder["DestDir"] == "{app}"
    assert {"recursesubdirs", "createallsubdirs"} <= set(folder["Flags"].split())
    assert "Excludes" not in folder
    assert (PACKAGING / icon["Source"]).resolve() == ICON and icon["DestDir"] == "{app}"
    assert (PACKAGING / document_icon["Source"]).resolve() == DOCUMENT_ICON and document_icon["DestDir"] == "{app}"
    assert "dist" not in _script().lower()  # no folder written in the script
    assert _setup()["OutputManifestFile"] == build.MANIFEST
    # The version comes from build.py (/DAppVersion), see test_fix_nom_version.py.
    assert _setup()["OutputBaseFilename"].replace("{#AppVersion}", APP_VERSION) + ".exe" == build.INSTALLER


# ---- point 3 --------------------------------------------------------------------------

def test_shortcuts_in_the_start_menu_and_on_the_desktop_of_the_user():
    icons = _entries("Icons")
    assert sorted(i["Name"] for i in icons) == [r"{userdesktop}\PurePDF", r"{userprograms}\PurePDF"]
    for icon in icons:
        assert icon["Filename"] == r"{app}\{#AppExe}"
        assert icon["IconFilename"] == r"{app}\EditeurPDF.ico"
        assert "Tasks" not in icon and "Check" not in icon  # always laid


# ---- points 4 and 5 -------------------------------------------------------------------

def test_open_with_under_hkcu_classes_only_and_removed_by_the_uninstaller():
    registry = _entries("Registry")
    assert all(e["Root"] == "HKCU" and e["Subkey"].startswith("Software\\Classes\\") for e in registry), registry
    by_key = {(e["Subkey"], e["ValueName"]): e for e in registry}
    assert len(by_key) == len(registry) == 4
    progid = rf"Software\Classes\{PROGID}"
    assert by_key[(progid, "")]["ValueData"] == "PurePDF"
    assert by_key[(progid, "")]["Flags"] == "uninsdeletekey"
    # A PDF file shows the icon of a document; the shortcuts keep the one of the application.
    assert by_key[(progid + r"\DefaultIcon", "")]["ValueData"] == r"{app}\EditeurPDF-document.ico"
    assert by_key[(progid + r"\shell\open\command", "")]["ValueData"] == r'"{app}\{#AppExe}" "%1"'
    open_with = by_key[(r"Software\Classes\.pdf\OpenWithProgids", PROGID)]
    assert open_with["Flags"] == "uninsdeletevalue" and open_with["ValueType"] == "string"
    # Every other entry lies under the key the uninstaller deletes; .pdf itself is never written.
    for (subkey, _name), entry in by_key.items():
        assert subkey.startswith(progid) or entry is open_with, subkey
    assert "userchoice" not in _script().lower()
    assert _setup()["ChangesAssociations"] == "yes"  # Windows is told of the change


def test_the_uninstaller_removes_nothing_else():
    sections = _sections()
    assert "UninstallRun" not in sections
    # step 99-moteur: the optional readers of tables (app/engine/ia_pieces.py), and nothing beside them
    assert [line for line in sections["UninstallDelete"] if line.strip() and not line.startswith(";")] == [
        r'Type: filesandordirs; Name: "{localappdata}\EditeurPDF\ia"']
    assert not any("\\ia" in line for line in sections["InstallDelete"]), "an upgrade keeps them"
    iss = _script().lower()
    rest = iss.replace(r'name: "{localappdata}\editeurpdf\ia"', "", 1)
    assert "appdata" not in rest and "preferences" not in rest
    assert "Uninstallable" not in _setup()  # default yes: listed in installed applications


# ---- point 6 --------------------------------------------------------------------------

def test_webview2_is_looked_for_in_the_registry_and_its_absence_said_without_blocking():
    code = "\n".join(_sections()["Code"])
    assert f"'{WEBVIEW2}'" in code
    found = _function("HasWebView2")
    for root in ("HKLM32", "HKLM64", "HKCU"):
        assert re.search(rf"WebView2Under\({root}\)", found), root
    assert "'pv'" in _function("WebView2Under")
    step = _function("CurStepChanged")
    assert "ssPostInstall" in step and "not HasWebView2" in step and "Microsoft Edge WebView2 Runtime" in step
    assert "Abort" not in code and "InitializeSetup" not in code  # never blocks the install
    assert "Files" in _sections() and "webview" not in "\n".join(_sections()["Files"]).lower()


# ---- point 7 --------------------------------------------------------------------------

def test_a_folder_with_an_accent_is_refused_and_one_without_is_proposed():
    check = _function("HasNonAscii")
    assert "Ord(S[I]) > 127" in check
    step = _function("NextButtonClick")
    assert "(CurPageID = wpSelectDir) and HasNonAscii(WizardDirValue)" in step
    assert "Result := False" in step and "WizardForm.DirEdit.Text := AsciiFolder" in step
    assert "accent" in step
    assert r"ExpandConstant('{sd}\PurePDF')" in _function("AsciiFolder")
    assert _setup()["DisableDirPage"] == "no"  # the folder is always shown, so always checked


# ---- point 8 --------------------------------------------------------------------------

def test_no_network_in_the_script():
    # Comments included: the whole file, not only what the compiler reads.
    iss = ISS.read_text(encoding="utf-8-sig").lower()
    for word in ("http", "://", "download", "idp", "www.", "ftp"):
        assert word not in iss, word
    run = _entries("Run")
    assert run == [{"Filename": r"{app}\{#AppExe}", "Description": "{cm:LaunchProgram,PurePDF}",
                    "Flags": "nowait postinstall skipifsilent"}]


# ---- points 9 to 12: build.py ----------------------------------------------------------

def _manifest(path: Path) -> set[Path]:
    rows = list(csv.DictReader(path.read_text(encoding="utf-8-sig").splitlines(), delimiter="\t"))
    assert rows, "empty manifest"
    return {Path(r["SourceFilename"].removeprefix("\\\\?\\")).resolve() for r in rows}


@pytest.fixture
def fake_build(tmp_path, monkeypatch):
    """PyInstaller writes a small folder; the start is replaced; ISCC stays real."""
    state = {"refuse": False, "events": [], "iscc": []}

    def run(cmd, *args, **kwargs):
        if "PyInstaller" in cmd:
            state["events"].append("pyinstaller")
            staging = Path(cmd[cmd.index("--distpath") + 1]) / build.NAME
            (staging / "_internal" / "sous dossier").mkdir(parents=True)
            for name in (build.EXE, build.names.pkg_name(), "LICENCES.txt",
                         "_internal/python312.dll", "_internal/sous dossier/b.pyd"):
                (staging / name).write_bytes(name.encode())
            return subprocess.CompletedProcess(cmd, 0)
        state["events"].append("iscc")
        state["iscc"].append(cmd)
        return _REAL_RUN(cmd, *args, **kwargs)

    def try_start(exe):
        state["events"].append("start")
        if state["refuse"]:
            raise build.RefusedError("[WinError 4551]")

    monkeypatch.setattr(build.subprocess, "run", run)
    monkeypatch.setattr(build, "try_start", try_start)
    monkeypatch.setattr(build.sign, "find_certificate", lambda: None)
    tessdata = tmp_path / "tessdata"
    tessdata.mkdir()
    for name in build.LANGUAGE_FILES:
        (tessdata / name).write_bytes(name.encode())
    state["dist"] = tmp_path / "out" / build.NAME
    state["installer"] = tmp_path / "out" / build.INSTALLER
    state["args"] = ["--dist", str(state["dist"]), "--tessdata", str(tessdata)]
    return state


@needs_iscc
def test_installer_is_compiled_before_the_start_and_made_even_when_windows_refuses(fake_build, capsys):
    fake_build["refuse"] = True
    assert build.main(fake_build["args"]) == build.REFUSED_EXIT
    assert fake_build["events"] == ["pyinstaller", "iscc", "start"]
    installer = fake_build["installer"]
    assert installer.read_bytes()[:2] == b"MZ"
    out, err = capsys.readouterr()
    digest = hashlib.sha256(installer.read_bytes()).hexdigest()
    assert f"installer: {installer}" in err and f"sha256 of {build.INSTALLER}: {digest}" in err
    assert f"L'installeur est produit quand même, pour un autre PC : {installer}" in err
    # The command: the folder and the version come from build.py.
    cmd = fake_build["iscc"][0]
    assert f"/DSourceDir={fake_build['dist'].resolve()}" in cmd and f"/DAppVersion={APP_VERSION}" in cmd
    # Every file of the folder, subfolders and tessdata included, is packed.
    dist = fake_build["dist"].resolve()
    folder = {p.resolve() for p in dist.rglob("*") if p.is_file()}
    assert dist / "tessdata" / "fra.traineddata" in folder and dist / "_internal" / "sous dossier" / "b.pyd" in folder
    packed = _manifest(installer.parent / build.MANIFEST)
    assert packed == folder | {ICON, DOCUMENT_ICON}, packed ^ (folder | {ICON, DOCUMENT_ICON})
    assert not (installer.parent / "build" / "installer").exists()


@needs_iscc
def test_installer_of_a_build_windows_lets_run(fake_build, capsys):
    assert build.main(fake_build["args"]) == 0
    assert fake_build["events"] == ["pyinstaller", "iscc", "start"]
    assert fake_build["installer"].is_file()
    assert (fake_build["dist"] / build.FINGERPRINT_FILE).is_file()


def test_missing_iscc_builds_the_folder_then_stops_with_its_own_code(fake_build, monkeypatch, tmp_path, capsys):
    monkeypatch.delenv(build.ENV_ISCC, raising=False)
    nowhere = [tmp_path / "absent" / "ISCC.exe"]
    monkeypatch.setattr(build, "iscc_candidates", lambda environ=None: nowhere)
    monkeypatch.setenv("PATH", str(tmp_path / "empty"))
    code = build.main(fake_build["args"])
    assert code == build.NO_ISCC_EXIT and code not in (0, 2, 3)
    assert fake_build["events"] == ["pyinstaller"]  # no compile, no start
    assert (fake_build["dist"] / build.EXE).is_file()
    assert not fake_build["installer"].exists() and not (fake_build["installer"].parent / build.MANIFEST).exists()
    err = capsys.readouterr().err
    assert "Inno Setup 7" in err and str(nowhere[0]) in err and "PATH" in err and build.ENV_ISCC in err


def test_iscc_is_looked_for_in_order(tmp_path, monkeypatch):
    def iscc(*parts):
        path = tmp_path.joinpath(*parts, "ISCC.exe")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"")
        return path

    environ = {"ProgramFiles": str(tmp_path / "pf"), "ProgramFiles(x86)": str(tmp_path / "pf86"),
               "LOCALAPPDATA": str(tmp_path / "local"), "PATH": str(tmp_path / "onpath")}
    candidates = build.iscc_candidates(environ)
    assert candidates[0] == Path(r"C:\Program Files\Inno Setup 7\ISCC.exe")
    assert candidates[1:] == [
        tmp_path / "pf" / "Inno Setup 7" / "ISCC.exe", tmp_path / "pf86" / "Inno Setup 7" / "ISCC.exe",
        tmp_path / "local" / "Programs" / "Inno Setup 7" / "ISCC.exe",
        tmp_path / "pf" / "Inno Setup 6" / "ISCC.exe", tmp_path / "pf86" / "Inno Setup 6" / "ISCC.exe",
        tmp_path / "local" / "Programs" / "Inno Setup 6" / "ISCC.exe"]
    monkeypatch.setattr(build, "iscc_candidates", lambda environ: candidates[1:])
    on_path = iscc("onpath")
    assert build.find_iscc(environ) == on_path
    six = iscc("local", "Programs", "Inno Setup 6")
    assert build.find_iscc(environ) == six
    seven = iscc("pf86", "Inno Setup 7")
    assert build.find_iscc(environ) == seven
    named = iscc("named")
    assert build.find_iscc({**environ, build.ENV_ISCC: str(named)}) == named


def test_a_variable_naming_a_missing_iscc_is_an_error_said_before_building(fake_build, monkeypatch, tmp_path, capsys):
    monkeypatch.setenv(build.ENV_ISCC, str(tmp_path / "nulle part" / "ISCC.exe"))
    assert build.main(fake_build["args"]) == 2
    assert fake_build["events"] == []
    err = capsys.readouterr().err
    assert build.ENV_ISCC in err and "nulle part" in err and "n'est pas un fichier" in err


@needs_iscc
def test_a_failed_compile_stops_and_keeps_the_previous_installer(fake_build, monkeypatch, tmp_path, capsys):
    broken = tmp_path / "broken.iss"
    broken.write_text(ISS.read_text(encoding="utf-8-sig").replace("[Files]", "[Files]\nSource: ;;;"),
                      encoding="utf-8")
    monkeypatch.setattr(build, "ISS", broken)
    fake_build["installer"].parent.mkdir(parents=True)
    fake_build["installer"].write_bytes(b"previous complete installer")
    assert build.main(fake_build["args"]) == 2
    assert fake_build["events"] == ["pyinstaller", "iscc"]  # no start after a failed compile
    assert fake_build["installer"].read_bytes() == b"previous complete installer"
    assert not (fake_build["installer"].parent / "build" / "installer").exists()
    err = capsys.readouterr().err
    assert "la compilation de l'installeur a échoué (ISCC, code 2)" in err and "build précédent" in err


def test_no_installer_option_builds_the_folder_alone(fake_build, monkeypatch):
    monkeypatch.setattr(build, "find_iscc", lambda *a: pytest.fail("ISCC looked for"))
    assert build.main([*fake_build["args"], "--no-installer"]) == 0
    assert fake_build["events"] == ["pyinstaller", "start"]
    assert not fake_build["installer"].exists()


def test_build_with_two_arguments_compiles_no_installer(fake_build, monkeypatch):
    monkeypatch.setattr(build, "compile_installer", lambda *a: pytest.fail("installer compiled"))
    tessdata = Path(fake_build["args"][3])
    build.build(fake_build["dist"], tessdata)
    assert fake_build["events"] == ["pyinstaller", "start"]


# ---- points 13 and 14: documents --------------------------------------------------------

def _prose(name: str) -> str:
    return re.sub(r"```.*?```|`[^`]*`", "", (DOCS / name).read_text(encoding="utf-8"), flags=re.S)


@pytest.mark.parametrize("name", ["installation.md", "guide.md"])
def test_documents_have_no_punctuation_dash(name):
    prose = _prose(name)
    assert "—" not in prose and "–" not in prose
    assert not re.search(r"\S - \S", prose)


def test_installation_document_says_how_to_build_export_and_what_stays():
    text = (DOCS / "installation.md").read_text(encoding="utf-8")
    for expected in (
            r".venv\Scripts\python.exe packaging\build.py", r"packaging\dist\PurePDF-Setup_v<version>.exe",
            r"C:\Program Files\Inno Setup 7\ISCC.exe", "EDITEUR_PDF_ISCC", "--no-installer",
            "code de sortie 4", "double clic", "sans réseau", r"%LOCALAPPDATA%\Programs\PurePDF",
            "menu Démarrer", "bureau", "Ouvrir avec", r"%APPDATA%\EditeurPDF\preferences.json",
            "Applications installées", "Microsoft Edge WebView2 Runtime", "n'est pas signé",
            "Contrôle intelligent des applications", "SmartScreen", "accent", "minute"):
        assert expected in text, expected


def test_guide_points_to_the_installer_and_no_longer_says_the_exe_is_left_unsigned():
    text = (DOCS / "guide.md").read_text(encoding="utf-8")
    section = text.split("## L'exécutable, pour un autre PC", 1)[1].split("\n## ", 1)[0]
    # Since 1.02 the built files carry the version in their name (packaging/names.py).
    assert "PurePDF-Setup_v<version>.exe" in section and "installation.md" in section
    current = section.replace("le `EditeurPDF.exe` d'avant la version 1.02", "")
    assert "EditeurPDF.exe" not in current and "PurePDF-Setup.exe" not in current
    assert "ne pas le signer" not in section

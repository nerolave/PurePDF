"""Step 75: the editor is named PurePDF, and its installer replaces the Éditeur PDF.

* No text the human reads says the former name: the code of ``app/``, the packaging and the
  guides. ``app/versions.py`` (the history of the past versions) keeps it, and so do the few
  lines that remove or explain what a version up to 1.41 left.
* What Windows, a PDF or the profile of the user holds keeps its identifier.
* With EDITEUR_PDF_TEST_EXE=1, the real upgrade: the installer of 1.41
  (``fixtures/e75_installeur_1_41.iss``, the file of that version, unchanged) then the one of
  this tree, both run. Only their identity is replaced, the same way in both: AppId, the root
  of the registry, the folders of the shortcuts. The installation of this PC is never touched.
"""

from __future__ import annotations

import os
import re
import secrets
import shutil
import subprocess
import sys
import time
import uuid
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "packaging"))
import build  # noqa: E402
import names  # noqa: E402

from app import __version__, icone_recents  # noqa: E402
from app.engine import richtext, textlayer  # noqa: E402
from app.routes import preferences  # noqa: E402

if sys.platform != "win32":
    pytest.skip("Windows only", allow_module_level=True)
import winreg  # noqa: E402

FORMER = re.compile("[ée]diteur[  ]pdf", re.I)
TEXTS = {".py", ".js", ".html", ".css", ".iss", ".spec", ".ps1", ".cmd", ".command", ".txt", ".md", ".svg"}
GUIDES = ["docs/guide.md", "docs/installation.md", "docs/essai_mac.md"]
# The lines that still say the former name, by file: what the upgrade removes or explains.
# app/demarrage.py: the slogan of the start window (step 76), « Lecteur et éditeur PDF, … », a description.
CLEANUP = {"app/versions.py": None, "app/demarrage.py": 1, "packaging/EditeurPDF.iss": 3, "packaging/installer.ps1": 2,
           "packaging/desinstaller.ps1": 2, "packaging/client/installer.cmd": 2,
           "packaging/client/desinstaller.cmd": 1, "docs/installation.md": 3}


def _texts():
    for top in ("app", "packaging"):
        for path in sorted((ROOT / top).rglob("*")):
            parts = set(path.relative_to(ROOT).parts)
            if path.is_file() and path.suffix in TEXTS and not parts & {"dist", "build", "__pycache__"}:
                yield path
    yield from (ROOT / g for g in GUIDES)


def test_no_text_says_the_former_name():
    seen, files = {}, 0
    for path in _texts():
        files += 1
        name = path.relative_to(ROOT).as_posix()
        lines = [n for n, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1)
                 if FORMER.search(line)]
        allowed = CLEANUP.get(name, 0)
        if allowed is not None and len(lines) != allowed:
            seen[name] = lines
    assert files > 100
    assert not seen, f"the former name is read in {seen}"


def test_the_delivered_files_are_named_purepdf():
    v = __version__
    assert names.exe_name(ROOT) == f"PurePDF_v{v}.exe"
    assert names.installer_name(ROOT) == f"PurePDF-Setup_v{v}.exe"
    assert names.client_stem(ROOT) == f"PurePDF-Python_v{v}"
    assert build.DEFAULT_DIST.name == "PurePDF"


# ---- the real upgrade, under an identity of test ----------------------------------------

APP_GUID = "421E5A90-CD77-483C-B629-9BB67F621519"
OLD_ISS = ROOT / "tests" / "fixtures" / "e75_installeur_1_41.iss"
UNINSTALL = r"Software\Microsoft\Windows\CurrentVersion\Uninstall"
SILENT = ["/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART"]


def test_what_windows_a_pdf_or_the_profile_holds_keeps_its_identifier(monkeypatch):
    monkeypatch.delenv("EDITEUR_PDF_PREFERENCES", raising=False)
    assert textlayer.KEY == "EditeurPDFTexte" and richtext.STYLE_MARK == "EditeurPDFStyle"
    assert icone_recents.APP_ID == "EditeurPDF.Editeur"
    assert preferences.preferences_path().parts[-2:] == ("EditeurPDF", "preferences.json")
    old, new = OLD_ISS.read_text(encoding="utf-8-sig"), build.ISS.read_text(encoding="utf-8-sig")
    for kept in ("AppId={{" + APP_GUID + "}", r"Software\Classes\EditeurPDF.Document",
                 "'EditeurPDF.Assembler'", "'EditeurPDF.Cherchable'", 'AppUserModelID: "EditeurPDF.Editeur"'):
        assert kept in old and old.count(kept) == new.count(kept), kept


def _tree(key: str) -> dict:
    """{subkey: {value name: data}} of every key under HKCU\\key, itself included."""
    found = {}
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as k:
            subs, values, _ = winreg.QueryInfoKey(k)
            found[key] = {n: d for n, d, _ in (winreg.EnumValue(k, i) for i in range(values))}
            children = [winreg.EnumKey(k, i) for i in range(subs)]
    except FileNotFoundError:
        return found
    for child in children:
        found.update(_tree(f"{key}\\{child}"))
    return found


class Essai:
    def __init__(self, base: Path):
        self.base, self.guid = base, str(uuid.uuid4()).upper()
        self.root = "Software\\EditeurPDF-Essai-" + secrets.token_hex(6)
        self.desk, self.start = base / "bureau", base / "demarrer"
        self.app = base / "Programs" / "EditeurPDF"
        self.entry = f"{UNINSTALL}\\{{{self.guid}}}_is1"
        for folder in (self.desk, self.start, base / "app", base / "packaging"):
            folder.mkdir(parents=True)
        for icon in ("EditeurPDF.ico", "EditeurPDF-document.ico"):
            shutil.copy(ROOT / "app" / icon, base / "app")
        shutil.copytree(ROOT / "packaging" / "marque", base / "packaging" / "marque")  # images of the installer (step 76)

    def setup(self, iss: Path, stem: str, version: str) -> Path:
        """The installer of ``iss`` under the identity of test, packing a small folder."""
        text = iss.read_text(encoding="utf-8-sig")
        for old, new in ((APP_GUID, self.guid), (r"Software\Classes", self.root + r"\Classes"),
                         ("{userdesktop}", str(self.desk)), ("{userprograms}", str(self.start)),
                         ("{autopf}", str(self.base / "Programs"))):
            assert old in text, old
            text = text.replace(old, new)
        source = self.base / f"source-{version}"
        (source / "_internal").mkdir(parents=True)
        for name in (f"{stem}_v{version}.exe", f"{stem}_v{version}.pkg", "_internal/code.txt"):
            (source / name).write_text(version, encoding="ascii")
        script = self.base / "packaging" / f"{version}.iss"
        script.write_text(text, encoding="utf-8-sig")
        out = self.base / f"out-{version}"
        done = subprocess.run([str(build.find_iscc()), "/Q", f"/O{out}", f"/DSourceDir={source}",
                               f"/DAppVersion={version}", str(script)], capture_output=True)
        assert done.returncode == 0, (done.stdout + done.stderr).decode("utf-8", "replace")[-1500:]
        return out / f"{stem}-Setup_v{version}.exe"

    def run(self, setup: Path, *args: str) -> None:
        done = subprocess.run([str(setup), *SILENT, "/CURRENTUSER", *args], timeout=180)
        assert done.returncode == 0, (setup.name, done.returncode)

    def uninstall(self) -> None:
        """The uninstaller goes on in a copy of itself: wait for its last act, the menus."""
        subprocess.run([str(self.app / "unins000.exe"), *SILENT], timeout=180, check=True)
        for _ in range(100):
            if not (self.app / "unins000.exe").exists() and not self.keys():
                return
            time.sleep(0.1)

    def keys(self) -> list[str]:
        return [k for k in _tree(self.root) if "\\EditeurPDF." in k]

    def shortcuts(self) -> list[str]:
        return sorted(p.name for folder in (self.desk, self.start) for p in folder.iterdir())

    def clean(self) -> None:
        if (self.app / "unins000.exe").is_file():
            self.uninstall()
        for top in (self.entry, self.root):  # both hold a random name made here
            for key in sorted(_tree(top), key=len, reverse=True):
                winreg.DeleteKey(winreg.HKEY_CURRENT_USER, key)


@pytest.fixture
def essai(tmp_path):
    e = Essai(tmp_path)
    yield e
    e.clean()


runs_installers = pytest.mark.skipif(not os.environ.get("EDITEUR_PDF_TEST_EXE"),
                                     reason="set EDITEUR_PDF_TEST_EXE=1 to run the installers")


@runs_installers
def test_installing_purepdf_over_the_editeur_pdf_leaves_one_program(essai):
    classes = essai.root + r"\Classes"
    essai.run(essai.setup(OLD_ISS, "EditeurPDF", "1.41"), f"/DIR={essai.app}")
    assert _tree(essai.entry)[essai.entry]["DisplayName"] == "Éditeur PDF"
    assert essai.shortcuts() == ["Éditeur PDF.lnk"] * 2
    assert (essai.app / "EditeurPDF_v1.41.exe").is_file()
    before = _tree(classes)

    essai.run(essai.setup(build.ISS, "PurePDF", "9.99"))  # no /DIR: the folder of the installed one

    entry = _tree(essai.entry)[essai.entry]
    assert entry["DisplayName"] == "PurePDF" and entry["DisplayVersion"] == "9.99"
    assert Path(entry["InstallLocation"]) == essai.app and not (essai.base / "Programs" / "PurePDF").exists()
    ours = [k for k, v in _tree(UNINSTALL).items() if str(essai.base).lower() in str(v.get("InstallLocation", "")).lower()]
    assert ours == [essai.entry]
    assert essai.shortcuts() == ["PurePDF.lnk"] * 2
    assert sorted(p.name for p in essai.app.glob("*_v*")) == ["PurePDF_v9.99.exe", "PurePDF_v9.99.pkg"]
    after = _tree(classes)
    assert set(after) == set(before), "a key of Windows is added or lost"
    exe = str(essai.app / "PurePDF_v9.99.exe")
    assert after[classes + r"\EditeurPDF.Document\shell\open\command"][""] == f'"{exe}" "%1"'
    assert "EditeurPDF.Document" in after[classes + r"\.pdf\OpenWithProgids"]
    captions = {k.rpartition("\\")[2]: v["MUIVerb"] for k, v in after.items() if "MUIVerb" in v}
    assert captions == {"EditeurPDF.Assembler": "Assembler avec PurePDF",
                        "EditeurPDF.Cherchable": "Rendre cherchable avec PurePDF"}
    assert exe in after[classes + r"\SystemFileAssociations\.pdf\shell\EditeurPDF.Assembler\command"][""]
    for key, values in after.items():
        assert not any(FORMER.search(str(d)) or "EditeurPDF_v" in str(d) for d in values.values()), (key, values)

    essai.uninstall()
    assert essai.shortcuts() == [] and not _tree(essai.entry)
    assert not essai.keys()


@runs_installers
def test_a_first_install_goes_to_the_folder_purepdf_and_leaves_a_shortcut_of_the_same_name(essai):
    essai.app = essai.base / "Programs" / "PurePDF"
    other = essai.desk / "Éditeur PDF.lnk"  # of the user, to another program (B04)
    subprocess.run(["powershell", "-NoProfile", "-Command",
                    "$s = (New-Object -ComObject WScript.Shell).CreateShortcut($env:E75_LINK);"
                    " $s.TargetPath = \"$env:SystemRoot\\System32\\notepad.exe\"; $s.Save()"],
                   env={**os.environ, "E75_LINK": str(other)}, check=True)
    essai.run(essai.setup(build.ISS, "PurePDF", "9.99"))
    assert (essai.app / "PurePDF_v9.99.exe").is_file()
    assert essai.shortcuts() == ["PurePDF.lnk"] * 2 + ["Éditeur PDF.lnk"]
    other.unlink()

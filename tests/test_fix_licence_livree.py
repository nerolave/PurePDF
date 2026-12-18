"""The licence of PurePDF (GNU AGPL 3.0) goes with each form of the program: the folder of the exe, the
installer and the Python kit. A build without LICENSE.txt stops instead of delivering without it.

PyInstaller, the start of the exe and the download of Python are replaced; ISCC stays real, on a small
folder, and nothing is installed.
"""

from __future__ import annotations

import csv
import importlib.util
import re
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PACKAGING = ROOT / "packaging"
TITLE = b"GNU AFFERO GENERAL PUBLIC LICENSE"
_REAL_RUN = subprocess.run


def _load(name: str):
    sys.path.insert(0, str(PACKAGING))
    try:
        spec = importlib.util.spec_from_file_location(f"licence_livree_{name}", PACKAGING / f"{name}.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module
    finally:
        sys.path.remove(str(PACKAGING))


build = _load("build")
build_client = _load("build_client")


def _iscc() -> bool:
    try:
        build.find_iscc()
    except build.BuildError:
        return False
    return True


def _lines(data: bytes) -> bytes:
    return data.replace(b"\r\n", b"\n")


@pytest.fixture
def faked(tmp_path, monkeypatch):
    """The commands run, PyInstaller writing a small folder."""
    ran = []

    def run(cmd, *args, **kwargs):
        if "PyInstaller" not in cmd:
            ran.append("iscc")
            return _REAL_RUN(cmd, *args, **kwargs)
        ran.append("pyinstaller")
        staging = Path(cmd[cmd.index("--distpath") + 1]) / build.NAME
        staging.mkdir(parents=True)
        for name in (build.EXE, build.names.pkg_name(), "LICENCES.txt"):
            (staging / name).write_bytes(name.encode())
        return subprocess.CompletedProcess(cmd, 0)

    monkeypatch.setattr(build.subprocess, "run", run)
    monkeypatch.setattr(build, "try_start", lambda exe: None)
    monkeypatch.setattr(build.sign, "find_certificate", lambda: None)
    tessdata = tmp_path / "tessdata"
    tessdata.mkdir()
    for name in build.LANGUAGE_FILES:
        (tessdata / name).write_bytes(b"x")
    return {"ran": ran, "tessdata": tessdata, "dist": tmp_path / "out" / build.NAME,
            "args": ["--dist", str(tmp_path / "out" / build.NAME), "--tessdata", str(tessdata)]}


def _python_kit(tmp_path, tessdata):
    """What build_client.assemble() takes: a package of Python and wheels, both tiny."""
    package = tmp_path / "python.nupkg"
    with zipfile.ZipFile(package, "w") as z:
        for name in ("python.exe", "pythonw.exe"):
            z.writestr(f"tools/{name}", b"x")
    wheels = tmp_path / "wheels"
    wheels.mkdir()
    (wheels / "pymupdf-2.1-cp311-abi3-win_amd64.whl").write_bytes(b"")
    kit = tmp_path / "kit"
    kit.mkdir()
    return kit, package, wheels, tessdata


def test_the_folder_of_the_exe_holds_the_licence(faked):
    assert build.main([*faked["args"], "--no-installer"]) == 0
    given = faked["dist"] / "LICENSE.txt"
    assert given.is_file(), sorted(p.name for p in faked["dist"].iterdir())
    assert given.read_bytes() == (ROOT / "LICENSE.txt").read_bytes() and TITLE in given.read_bytes()


@pytest.mark.skipif(not _iscc(), reason="ISCC (Inno Setup) is absent")
def test_the_installer_packs_the_licence_into_the_folder_of_the_program(faked):
    assert build.main(faked["args"]) == 0
    assert faked["ran"] == ["pyinstaller", "iscc"]
    text = (faked["dist"].parent / build.MANIFEST).read_text(encoding="utf-8-sig")
    rows = [r for r in csv.DictReader(text.splitlines(), delimiter="\t")
            if Path(r["SourceFilename"]).name == "LICENSE.txt"]
    assert len(rows) == 1, text
    source = Path(rows[0]["SourceFilename"].removeprefix("\\\\?\\")).resolve()
    assert source == (faked["dist"] / "LICENSE.txt").resolve()


def test_the_python_kit_holds_the_licence_and_its_installer_copies_it(faked, tmp_path):
    kit, *rest = _python_kit(tmp_path, faked["tessdata"])
    build_client.assemble(kit, *rest)
    data = (kit / "LICENSE.txt").read_bytes()
    assert _lines(data) == _lines((ROOT / "LICENSE.txt").read_bytes()) and TITLE in data
    script = (kit / "installer.cmd").read_bytes().decode("utf-8")
    copied = re.search(r"for %%F in \(([^)]*)\) do \(\s*copy /y", script)
    assert copied and "LICENSE.txt" in copied.group(1).split(), copied


@pytest.mark.parametrize("content", [None, b"", b"Another licence"], ids=["absent", "empty", "other"])
def test_no_build_without_the_licence(faked, tmp_path, monkeypatch, capsys, content):
    """The exe and its installer: refused before PyInstaller, the previous build left as it was."""
    bare = tmp_path / "depot"
    bare.mkdir()
    if content is not None:
        (bare / "LICENSE.txt").write_bytes(content)
    real = build.find_license
    monkeypatch.setattr(build, "find_license", lambda: real(bare))
    faked["dist"].mkdir(parents=True)
    previous = faked["dist"] / build.EXE
    previous.write_bytes(b"previous")
    assert build.main(faked["args"]) == 2
    assert faked["ran"] == [] and previous.read_bytes() == b"previous"
    err = capsys.readouterr().err
    assert "build failed" in err and "LICENSE.txt" in err, err


def test_no_python_kit_without_the_licence(tmp_path, monkeypatch):
    """Refused before the previous kit is removed and before any download."""
    def refused(*_args):
        raise build_client.build.BuildError("no licence")

    monkeypatch.setattr(build_client.build, "find_license", refused)
    monkeypatch.setattr(build_client, "fetch_python", lambda cache: pytest.fail("a download was started"))
    previous = tmp_path / "PurePDF-Python_v1.00.zip"
    previous.write_bytes(b"previous")
    with pytest.raises(build_client.build.BuildError):
        build_client.main(["--dist", str(tmp_path)])
    assert previous.read_bytes() == b"previous"


def test_a_folder_without_the_licence_gives_no_kit(faked, tmp_path):
    """assemble() on a copy of the repository that lacks LICENSE.txt."""
    root = tmp_path / "depot"
    (root / "app").mkdir(parents=True)
    (root / "app" / "__init__.py").write_text('__version__ = "9.99"\n', encoding="utf-8")
    client = root / "packaging" / "client"
    client.mkdir(parents=True)
    for name in build_client.CLIENT_FILES:
        (client / name).write_bytes(b"x")
    kit, *rest = _python_kit(tmp_path, faked["tessdata"])
    with pytest.raises(build_client.build.BuildError, match="LICENSE.txt"):
        build_client.assemble(kit, *rest, root=root)

"""Fix nom-version: the built exe and the installer carry the version in their name.

With ``__version__ = "1.02"`` in app/__init__.py, PyInstaller writes
``PurePDF_v1.02.exe`` in the folder ``PurePDF`` and Inno Setup writes
``PurePDF-Setup_v1.02.exe``. The version is read from app/__init__.py at build
time, never written in the spec nor in the .iss: the tests evaluate the name the
spec gives to EXE() and the names the .iss builds from the AppVersion that build.py
passes, against ``app.__version__`` of this tree.
"""

from __future__ import annotations

import ast
import importlib.util
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PACKAGING = ROOT / "packaging"
SPEC = PACKAGING / "EditeurPDF.spec"
ISS = PACKAGING / "EditeurPDF.iss"


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


build = _load("fix_nom_build", PACKAGING / "build.py")
names = _load("fix_nom_names", PACKAGING / "names.py")
APP_VERSION = _load("fix_nom_app", ROOT / "app" / "__init__.py").__version__
EXE = f"PurePDF_v{APP_VERSION}.exe"
INSTALLER = f"PurePDF-Setup_v{APP_VERSION}.exe"


# ---- the spec ---------------------------------------------------------------------------

def _spec_call_name(callee: str) -> str:
    """The value of ``name=`` of the call ``callee(...)`` of the spec, evaluated.

    The names it uses are taken from the top level assignments of the spec, with
    ``names`` (packaging/names.py) and ``ROOT`` as the spec has them.
    """
    tree = ast.parse(SPEC.read_text(encoding="utf-8"))
    assigned = {t.id: node.value for node in tree.body if isinstance(node, ast.Assign)
                for t in node.targets if isinstance(t, ast.Name)}
    calls = [node for node in ast.walk(tree) if isinstance(node, ast.Call)
             and isinstance(node.func, ast.Name) and node.func.id == callee]
    assert len(calls) == 1, callee
    (keyword,) = [k for k in calls[0].keywords if k.arg == "name"]
    namespace = {"names": names, "ROOT": ROOT}
    for used in {n.id for n in ast.walk(keyword.value) if isinstance(n, ast.Name)} - namespace.keys():
        namespace[used] = eval(compile(ast.Expression(assigned[used]), str(SPEC), "eval"), namespace)
    return eval(compile(ast.Expression(keyword.value), str(SPEC), "eval"), namespace)


def test_the_spec_names_the_exe_after_the_version_and_keeps_the_folder_name():
    assert _spec_call_name("EXE") + ".exe" == EXE
    assert _spec_call_name("COLLECT") == "PurePDF"
    spec = SPEC.read_text(encoding="utf-8")
    # Read from app/__init__.py, never written in the code of the spec.
    literals = [n.value for n in ast.walk(ast.parse(spec)) if isinstance(n, ast.Constant)]
    assert not [v for v in literals if isinstance(v, str) and APP_VERSION in v]
    assert 'vinfo.StringStruct("OriginalFilename", EXE_STEM + ".exe")' in spec


def test_build_and_names_agree_with_the_spec():
    assert names.app_version(ROOT) == APP_VERSION
    assert build.EXE == names.exe_name(ROOT) == EXE
    assert build.INSTALLER == names.installer_name(ROOT) == INSTALLER
    assert names.pkg_name(ROOT) == f"PurePDF_v{APP_VERSION}.pkg"


def test_a_new_version_gives_new_names(tmp_path):
    (tmp_path / "app").mkdir()
    (tmp_path / "app" / "__init__.py").write_text('__version__ = "1.03"\n', encoding="utf-8")
    assert names.exe_name(tmp_path) == "PurePDF_v1.03.exe"
    assert names.installer_name(tmp_path) == "PurePDF-Setup_v1.03.exe"


# ---- the .iss ---------------------------------------------------------------------------

def _iss() -> str:
    return ISS.read_text(encoding="utf-8-sig")


def _defines(version: str) -> dict[str, str]:
    """The ``#define`` of the .iss, evaluated as ISPP does for ``"a" + AppVersion + "b"``."""
    values = {"AppVersion": version}
    for name, expression in re.findall(r"^#define (\w+) (.+)$", _iss(), re.M):
        parts = []
        for term in expression.split("+"):
            term = term.strip()
            parts.append(term[1:-1] if term.startswith('"') else values[term])
        values[name] = "".join(parts)
    return values


def _expand(text: str, version: str = APP_VERSION) -> str:
    defines = _defines(version)
    return re.sub(r"\{#(\w+)\}", lambda m: defines[m.group(1)], text)


def _lines(section: str) -> list[str]:
    found = re.search(rf"^\[{section}\]\r?\n(.*?)(?=^\[|\Z)", _iss(), re.S | re.M)
    assert found, section
    return [line for line in found.group(1).splitlines() if line.strip() and not line.startswith(";")]


def test_the_iss_names_the_installer_and_every_exe_after_the_version():
    setup = dict(line.split("=", 1) for line in _lines("Setup"))
    assert _expand(setup["OutputBaseFilename"]) + ".exe" == INSTALLER
    assert _defines(APP_VERSION)["AppExe"] == EXE
    assert _defines("1.03")["AppExe"] == "PurePDF_v1.03.exe"  # from the version given by build.py
    launched = [line for section in ("Icons", "Run") for line in _lines(section)]
    launched += [line for line in _lines("Registry") if r"shell\open\command" in line]
    assert len(launched) == 4, launched
    for line in launched:
        assert rf"{{app}}\{EXE}" in _expand(line), line
    # Nothing but [InstallDelete] names the exe without the version.
    rest = re.sub(r"^\[InstallDelete\]\r?\n.*?(?=^\[)", "", _iss(), flags=re.S | re.M)
    assert "EditeurPDF.exe" not in rest
    assert not [line for line in rest.splitlines() if APP_VERSION in line and not line.startswith(";")]


def test_an_upgrade_removes_the_exe_of_an_older_version_or_unversioned():
    assert _lines("InstallDelete") == [
        r"""Type: files; Name: "{userprograms}\Éditeur PDF.lnk"; Check: StartsTheFormerExe('{userprograms}\Éditeur PDF.lnk')""",
        r"""Type: files; Name: "{userdesktop}\Éditeur PDF.lnk"; Check: StartsTheFormerExe('{userdesktop}\Éditeur PDF.lnk')""",
        r'Type: files; Name: "{app}\EditeurPDF_v*.exe"',
        r'Type: files; Name: "{app}\EditeurPDF_v*.pkg"',
        r'Type: files; Name: "{app}\PurePDF_v*.exe"',
        r'Type: files; Name: "{app}\PurePDF_v*.pkg"',
        r'Type: files; Name: "{app}\EditeurPDF.exe"',
        r'Type: files; Name: "{app}\EditeurPDF.pkg"']


# ---- build.py: the files of an older build ----------------------------------------------

@pytest.fixture
def fake_pyinstaller(tmp_path, monkeypatch):
    def run(cmd, check, cwd, env):
        staging = Path(cmd[cmd.index("--distpath") + 1]) / build.NAME
        staging.mkdir(parents=True)
        (staging / build.EXE).write_bytes(b"exe")

    monkeypatch.setattr(build.subprocess, "run", run)
    monkeypatch.setattr(build, "try_start", lambda exe: None)
    tessdata = tmp_path / "tessdata"
    tessdata.mkdir()
    for name in build.LANGUAGE_FILES:
        (tessdata / name).write_bytes(b"x")
    return tmp_path / "out", tessdata


@pytest.mark.parametrize("old", ["EditeurPDF.exe", "EditeurPDF_v1.01.exe", "PurePDF_v1.01.exe"])
def test_a_build_replaces_the_folder_of_an_older_version_and_its_installers(fake_pyinstaller, old, capsys):
    out, tessdata = fake_pyinstaller
    dist = out / build.NAME
    dist.mkdir(parents=True)
    (dist / old).write_bytes(b"old exe")
    stale = [out / "EditeurPDF-Setup.exe", out / "EditeurPDF-Setup_v1.01.exe", out / "PurePDF-Setup_v1.01.exe"]
    for path in stale:
        path.write_bytes(b"old installer")
    current = out / build.INSTALLER
    current.write_bytes(b"installer of this version")
    other = out / "notes.txt"
    other.write_text("kept")
    build.build(dist, tessdata)
    assert sorted(p.name for p in dist.iterdir() if p.suffix == ".exe") == [EXE]
    assert not any(path.exists() for path in stale)
    assert current.read_bytes() == b"installer of this version"  # replaced by a compile only
    assert other.read_text() == "kept"
    err = capsys.readouterr().err
    for path in stale:
        assert f"removed the stale installer {path}" in err


def test_main_prints_the_two_final_paths(fake_pyinstaller, monkeypatch, capsys):
    out, tessdata = fake_pyinstaller
    monkeypatch.setattr(build.sign, "find_certificate", lambda: None)
    assert build.main(["--dist", str(out / build.NAME), "--tessdata", str(tessdata), "--no-installer"]) == 0
    err = capsys.readouterr().err
    assert f"final exe: {(out / build.NAME / EXE).resolve()}" in err
    assert f"final installer: {(out / INSTALLER).resolve()} (absent)" in err

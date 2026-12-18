"""Step 23, B42 (step 14, B05): ISCC missing or --no-installer: a PurePDF-Setup_v<version>.exe
of a previous build stays in packaging/dist without the message saying so.

packaging/build.py: the failed compile says « <installer> reste celui d'un build précédent »,
but the NoIsccError message and --no-installer only say the installer is not built, and the
last line « final installer: <path> » shows the old file as if this build had made it.

Expected: the same warning as for the failed compile, so that an old version is not exported;
recipe 10 of step 14 holds (no installer is written). PyInstaller and the start check are
replaced (as in tests/test_e14_installeur.py); nothing is built for real.
"""

from __future__ import annotations

import importlib.util
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Windows only")


def _load():
    spec = importlib.util.spec_from_file_location("e23_build", ROOT / "packaging" / "build.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


build = _load()
OLD = b"installer of a previous build"


@pytest.fixture
def fake_build(tmp_path, monkeypatch):
    events = []

    def run(cmd, *args, **kwargs):
        if "PyInstaller" not in cmd:
            raise RuntimeError(f"unexpected command {cmd}")
        events.append("pyinstaller")
        staging = Path(cmd[cmd.index("--distpath") + 1]) / build.NAME
        staging.mkdir(parents=True)
        (staging / build.EXE).write_bytes(b"exe")
        return subprocess.CompletedProcess(cmd, 0)

    monkeypatch.setattr(build.subprocess, "run", run)
    monkeypatch.setattr(build, "try_start", lambda exe: events.append("start"))
    monkeypatch.setattr(build.sign, "find_certificate", lambda: None)
    tessdata = tmp_path / "tessdata"
    tessdata.mkdir()
    for name in build.LANGUAGE_FILES:
        (tessdata / name).write_bytes(name.encode())
    out = tmp_path / "out"
    out.mkdir()
    installer = out / build.INSTALLER
    installer.write_bytes(OLD)
    return {"events": events, "installer": installer.resolve(),
            "args": ["--dist", str(out / build.NAME), "--tessdata", str(tessdata)]}


def _said_previous(err: str, installer: Path) -> None:
    assert f"{installer} reste celui d'un build précédent" in err, err
    final = [line for line in err.splitlines() if line.startswith("final installer:")]
    assert final and "build précédent" in final[-1], final


def test_missing_iscc_says_the_installer_beside_is_from_a_previous_build(fake_build, monkeypatch, tmp_path, capsys):
    monkeypatch.delenv(build.ENV_ISCC, raising=False)
    monkeypatch.setattr(build, "iscc_candidates", lambda environ=None: [tmp_path / "nowhere" / "ISCC.exe"])
    monkeypatch.setenv("PATH", str(tmp_path / "empty"))
    assert build.main(fake_build["args"]) == build.NO_ISCC_EXIT
    assert fake_build["events"] == ["pyinstaller"]
    assert fake_build["installer"].read_bytes() == OLD  # recipe 10: no installer written
    _said_previous(capsys.readouterr().err, fake_build["installer"])


def test_no_installer_option_says_the_installer_beside_is_from_a_previous_build(fake_build, monkeypatch, capsys):
    monkeypatch.setattr(build, "find_iscc", lambda *a: pytest.fail("ISCC looked for"))
    assert build.main([*fake_build["args"], "--no-installer"]) == 0
    assert fake_build["events"] == ["pyinstaller", "start"]
    assert fake_build["installer"].read_bytes() == OLD
    _said_previous(capsys.readouterr().err, fake_build["installer"])


def test_without_a_previous_installer_nothing_is_said(fake_build, monkeypatch, capsys):
    fake_build["installer"].unlink()
    monkeypatch.setattr(build, "find_iscc", lambda *a: pytest.fail("ISCC looked for"))
    assert build.main([*fake_build["args"], "--no-installer"]) == 0
    err = capsys.readouterr().err
    assert "build précédent" not in err, err
    assert f"final installer: {fake_build['installer']} (absent)" in err, err

"""Client kit run by a signed Python (packaging/build_client.py, packaging/client/).

Measured 2026-11-17 on the PC of the human with Smart App Control on: the self signed
exe is blocked, the editor run by pythonw.exe of the Python Software Foundation works.
These tests hold the kit's contract without the network: names, the offline install,
the shortcut command, the CRLF of the scripts, what the uninstaller keeps.
"""

import re
import sys
import zipfile
from pathlib import Path

import pytest

import app

ROOT = Path(__file__).resolve().parents[1]
CLIENT = ROOT / "packaging" / "client"
sys.path.insert(0, str(ROOT / "packaging"))
import build_client  # noqa: E402
import names  # noqa: E402


def read(name: str) -> str:
    return (CLIENT / name).read_text(encoding="utf-8")


def commands(name: str) -> str:
    """The script without its ``rem`` comments."""
    return "\n".join(line for line in read(name).splitlines()
                     if not line.lstrip().lower().startswith("rem "))


def test_client_name_carries_the_version():
    assert names.client_stem() == f"PurePDF-Python_v{app.__version__}"


def test_zip_keeps_the_whole_version(tmp_path):
    kit = tmp_path / "PurePDF-Python_v1.02"
    kit.mkdir()
    (kit / "version.txt").write_text("1.02")
    archive = build_client.write_zip(kit)
    assert archive.name == "PurePDF-Python_v1.02.zip"
    with zipfile.ZipFile(archive) as z:
        assert z.namelist() == ["PurePDF-Python_v1.02/version.txt"]


def test_requirements_pin_every_wheel(tmp_path):
    for wheel in ["pymupdf-2.1-cp311-abi3-win_amd64.whl", "fastapi-0.162.7-py3-none-any.whl",
                  "Bottle-0.13.4-py2.py3-none-any.whl"]:
        (tmp_path / wheel).write_bytes(b"")
    assert build_client.requirements_of(tmp_path) == \
        "Bottle==0.13.4\nfastapi==0.162.7\npymupdf==2.1\n"


def test_python_package_is_pinned_by_hash():
    assert re.fullmatch(r"[0-9a-f]{64}", build_client.PYTHON_SHA256)
    assert build_client.PYTHON_VERSION in build_client.PYTHON_URL


def test_assemble_lays_out_the_kit(tmp_path):
    package = tmp_path / "python.nupkg"
    with zipfile.ZipFile(package, "w") as z:
        for name in ["python.exe", "pythonw.exe", "Lib/os.py"]:
            z.writestr(f"tools/{name}", b"x")
        z.writestr("python.nuspec", b"x")
    wheels = tmp_path / "wheels"
    wheels.mkdir()
    (wheels / "pymupdf-2.1-cp311-abi3-win_amd64.whl").write_bytes(b"")
    tessdata = tmp_path / "tessdata"
    tessdata.mkdir()
    for name in ["fra.traineddata", "eng.traineddata"]:
        (tessdata / name).write_bytes(b"x")
    kit = tmp_path / "kit"
    kit.mkdir()
    build_client.assemble(kit, package, wheels, tessdata)
    for path in ["python/pythonw.exe", "python/Lib/os.py", "roues", "app/__init__.py",
                 "app/static/index.html", "tessdata/fra.traineddata", "installer.cmd",
                 "desinstaller.cmd", "diagnostic.py", "LISEZMOI.txt", "version.txt"]:
        assert (kit / path).exists(), path
    assert not (kit / "python.nuspec").exists() and not (kit / "python" / "python.nuspec").exists()
    assert not list((kit / "app").rglob("__pycache__"))
    assert (kit / "requirements.txt").read_text() == "pymupdf==2.1\n"
    assert (kit / "version.txt").read_bytes() == app.__version__.encode() + b"\r\n"
    for name in ["installer.cmd", "desinstaller.cmd", "LISEZMOI.txt"]:
        data = (kit / name).read_bytes()
        assert b"\r\n" in data and not re.search(rb"(?<!\r)\n", data), name


def test_installer_installs_offline_into_a_private_python():
    text = commands("installer.cmd")
    assert r'set "DEST=%LOCALAPPDATA%\Programs\EditeurPDF-Python"' in text
    assert "-m pip install --no-index --find-links" in text
    assert text.count("/MIR") == 1 and "for %%D in (python app tessdata)" in text
    assert "diagnostic.py" in text


def test_shortcut_runs_pythonw_isolated_from_the_environment():
    text = read("installer.cmd")
    assert r'set "EP_TARGET=%DEST%\python\pythonw.exe"' in text
    # -E: no PYTHONPATH of the client; -s: no user site-packages.
    assert "$s.Arguments = '-E -s -m app'" in text
    assert "GetFolderPath('Desktop')" in text and "GetFolderPath('Programs')" in text


@pytest.mark.parametrize("name", ["installer.cmd", "desinstaller.cmd", "diagnostic.py"])
def test_no_network(name):
    assert not re.search(r"https?://|Invoke-WebRequest|urllib|curl ", read(name)), name


def test_uninstaller_keeps_preferences_and_removes_only_its_folder():
    text = commands("desinstaller.cmd")
    assert r'set "DEST=%LOCALAPPDATA%\Programs\EditeurPDF-Python"' in text
    removals = re.findall(r'rmdir /s /q "([^"]+)"', text)
    assert removals == ["%DEST%"]
    assert "APPDATA%\\EditeurPDF" not in text.replace("%LOCALAPPDATA%", "")
    assert text.rstrip().splitlines()[-1].startswith("(goto) 2>nul & ")

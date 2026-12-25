"""Step 37, points 5 to 8 of the recipe: the Mac kit, built on this PC, checked without a Mac.

* ``packaging/build_mac.py``: the tags of a macOS wheel, the offline resolution of the
  wheels (markers read for macOS), the zip with its Unix modes;
* the editor imports without the packages the kit leaves out;
* ``PurePDF.command`` and ``Relevé pour le développeur.command`` run by the bash of
  Git, with stand-ins of the tools of macOS (``sw_vers``, ``sysctl``, ``uname``, ``xattr``,
  ``osascript``, ``ditto``, ``open``) put first in ``PATH`` by ``EDITEUR_PDF_KIT_PATH``, and a
  fake portable Python whose ``python3`` writes down how it was called;
* the kit itself, ``versions/mac/PurePDF-Mac_v<version>.zip`` of the main copy, when it
  is built: its files, modes, line ends, wheels, Python archive and SHA256.
"""

from __future__ import annotations

import hashlib
import importlib.util
import io
import os
import shutil
import stat
import subprocess
import sys
import tarfile
import textwrap
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
MAC = ROOT / "packaging" / "mac"
LAUNCH = "PurePDF.command"
REPORT = "Relevé pour le développeur.command"


def _load_build_mac():
    spec = importlib.util.spec_from_file_location("build_mac_e37", ROOT / "packaging" / "build_mac.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


bm = _load_build_mac()


# ---- tags and offline resolution ---------------------------------------------------------

@pytest.mark.parametrize("name, ok", [
    ("pymupdf-2.1-cp311-abi3-macosx_11_0_arm64.whl", True),
    ("numpy-2.5.4-cp312-cp312-macosx_11_0_arm64.whl", True),
    ("numpy-2.5.4-cp312-cp312-macosx_14_0_arm64.whl", False),          # newer than macOS 13
    ("opencv_python_headless-5.0.0.93-cp37-abi3-macosx_13_0_arm64.whl", True),
    ("lxml-6.1.3-cp312-cp312-macosx_10_13_universal2.whl", True),
    ("pymupdf-1.28.2-cp310-abi3-macosx_10_15_x86_64.whl", False),       # Intel only
    ("pymupdf-2.1-cp311-abi3-win_amd64.whl", False),
    ("numpy-2.5.4-cp313-cp313-macosx_11_0_arm64.whl", False),          # another Python
    ("fastapi-0.162.7-py3-none-any.whl", True),
    ("bottle-0.13.4-py2.py3-none-any.whl", True),
])
def test_a_wheel_is_kept_only_for_python_312_on_macos_13_with_an_apple_processor(name, ok):
    assert bm.mac_compatible(name, "arm64") is ok


def _wheel(folder: Path, name: str, version: str, tag: str, requires: list[str]) -> None:
    dist = f"{name.replace('-', '_')}-{version}"
    meta = f"Metadata-Version: 2.1\nName: {name}\nVersion: {version}\n"
    meta += "".join(f"Requires-Dist: {r}\n" for r in requires)
    with zipfile.ZipFile(folder / f"{dist}-{tag}.whl", "w") as z:
        z.writestr(f"{dist}.dist-info/METADATA", meta)


def test_check_wheels_reads_the_markers_for_macos_and_names_what_is_missing(tmp_path):
    mac, anyw = "cp312-cp312-macosx_11_0_arm64", "py3-none-any"
    _wheel(tmp_path, "alpha", "1.0", mac, ['beta>=2', 'winonly; sys_platform == "win32"',
                                           'gamma; sys_platform == "darwin"', 'onnxruntime'])
    _wheel(tmp_path, "beta", "2.0", anyw, [])
    _wheel(tmp_path, "delta", "1.0", "cp312-cp312-win_amd64", [])
    pins = {"alpha": bm.Version("1.0"), "beta": bm.Version("2.0"), "delta": bm.Version("1.0")}
    problems = bm.check_wheels(tmp_path, "arm64", pins)
    assert problems == ["arm64: no wheel of delta==1.0 for macOS 13",
                        'arm64: alpha requires gamma; sys_platform == "darwin", not in mac.txt']
    # a dependency pinned at a version it refuses
    _wheel(tmp_path, "epsilon", "1.0", anyw, ["beta<2"])
    pins = {"beta": bm.Version("2.0"), "epsilon": bm.Version("1.0")}
    assert bm.check_wheels(tmp_path, "arm64", pins) == ["arm64: epsilon requires beta<2, pinned 2.0"]


def test_the_requirements_of_the_kit_are_all_pinned_and_follow_the_windows_pins():
    pins = bm.read_requirements()
    assert pins["pymupdf"] == bm.Version("2.1") and "pywebview" in pins and "pyobjc-framework-webkit" in pins
    windows = {}
    for f in sorted((ROOT / "requirements").glob("e0*.txt")):
        windows.update(bm.read_requirements(f))
    for name, version in pins.items():
        if name in windows:
            assert windows[name] == version, name
    assert not (set(pins) & bm.NOT_SHIPPED)


def test_the_editor_imports_without_the_packages_the_kit_leaves_out():
    blocked = sorted({"pymupdf4llm", "pymupdf_layout", "onnxruntime", "networkx", "yaml", "tabulate",
                      "psutil", "flatbuffers", "google", "packaging"})
    code = textwrap.dedent(f"""
        import importlib, pkgutil, sys
        BLOCKED = {blocked!r}
        class Block:
            def find_spec(self, name, path=None, target=None):
                if name.split(".")[0] in BLOCKED:
                    raise ImportError("left out of the Mac kit: " + name)
        sys.meta_path.insert(0, Block())
        import app.server, app.window, app.__main__
        import app.engine, app.routes
        for pkg in (app.engine, app.routes):
            for m in pkgutil.iter_modules(pkg.__path__):
                importlib.import_module(pkg.__name__ + "." + m.name)
        app.server.create_app(token="t", port=1)
        import pdf2docx.converter, webview
        print("ok")
    """)
    # the child gets the path of pytest (the packages of the .venv under the Python of the machine too)
    env = {**os.environ, "PYTHONPATH": os.pathsep.join([str(ROOT), *sys.path])}
    out = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True, timeout=120,
                         env=env)
    assert out.returncode == 0 and out.stdout.strip().endswith("ok"), out.stderr[-3000:]


# ---- the zip -------------------------------------------------------------------------------

def test_the_zip_keeps_the_unix_modes_the_command_files_executable(tmp_path):
    kit = tmp_path / "PurePDF-Mac_v9.99"
    (kit / "support").mkdir(parents=True)
    (kit / LAUNCH).write_bytes(b"#!/bin/bash\necho ok\n")
    (kit / "LISEZMOI.txt").write_text("x", encoding="utf-8")
    (kit / "support" / "w.whl").write_bytes(b"PK")
    target = tmp_path / "kit.zip"
    bm.write_zip(kit, target)
    with zipfile.ZipFile(target) as z:
        infos = {i.filename: i for i in z.infolist()}
    assert set(infos) == {"PurePDF-Mac_v9.99/", "PurePDF-Mac_v9.99/support/",
                          f"PurePDF-Mac_v9.99/{LAUNCH}", "PurePDF-Mac_v9.99/LISEZMOI.txt",
                          "PurePDF-Mac_v9.99/support/w.whl"}
    assert all(i.create_system == 3 for i in infos.values())
    assert infos[f"PurePDF-Mac_v9.99/{LAUNCH}"].external_attr >> 16 == 0o100755
    assert infos["PurePDF-Mac_v9.99/LISEZMOI.txt"].external_attr >> 16 == 0o100644
    assert stat.S_ISDIR(infos["PurePDF-Mac_v9.99/support/"].external_attr >> 16)
    assert infos["PurePDF-Mac_v9.99/support/w.whl"].compress_type == zipfile.ZIP_STORED


def test_the_scripts_of_the_kit_get_lf_line_ends_even_from_a_crlf_checkout(tmp_path):
    source = tmp_path / "a.command"
    source.write_bytes(b"#!/bin/bash\r\necho ok\r\n")
    bm._write(source, tmp_path / "out" / "a.command")
    assert (tmp_path / "out" / "a.command").read_bytes() == b"#!/bin/bash\necho ok\n"


# ---- the two .command, run by bash with stand-ins of macOS -----------------------------------

def _bash() -> str | None:
    if os.name != "nt":
        return "/bin/bash"
    git = shutil.which("git")
    candidates = [Path(git).resolve().parents[1] / "bin" / "bash.exe"] if git else []
    candidates.append(Path(r"C:\Program Files\Git\bin\bash.exe"))
    return next((str(c) for c in candidates if c.is_file()), None)


BASH = _bash()
needs_bash = pytest.mark.skipif(BASH is None, reason="no bash of Git on this PC")

STUBS = {
    "sw_vers": 'if [ "${1:-}" = "-productVersion" ]; then echo "$STUB_MACOS"; '
               'else printf "ProductName:\\tmacOS\\nProductVersion:\\t%s\\n" "$STUB_MACOS"; fi',
    "uname": 'if [ "${1:-}" = "-m" ]; then echo "$STUB_ARCH"; else echo Darwin; fi',
    "sysctl": 'case "$*" in *proc_translated*) echo "${STUB_ROSETTA:-}";; *brand*) echo "Apple M2";; '
              '*hw.model*) echo "Mac14,2";; *) echo 8589934592;; esac',
    "xattr": 'echo "xattr $*" >> "$STUB_LOG"',
    "osascript": 'echo "osascript $*" >> "$STUB_LOG"',
    "open": 'echo "open $*" >> "$STUB_LOG"',
    "ps": 'echo "${STUB_PS:-}"',
    "ditto": '[ "$1 $2 $3" = "-c -k --keepParent" ] || exit 9; '
             '"$STUB_PY" -c "import shutil,sys,os; s=sys.argv[1]; '
             'shutil.make_archive(sys.argv[2][:-4], \'zip\', os.path.dirname(s), os.path.basename(s))" "$4" "$5"',
}
FAKE_PYTHON = """#!/bin/bash
echo "python3 $* | PYTHONPATH=${PYTHONPATH:-} | NOUSERSITE=${PYTHONNOUSERSITE:-} | NOCACHE=${PIP_NO_CACHE_DIR:-}" >> "$STUB_LOG"
if [ "${3:-}" = "pip" ]; then
    while [ $# -gt 0 ]; do [ "$1" = "--target" ] && mkdir -p "$2" && touch "$2/installed"; shift; done
fi
exit 0
"""


def _posix(path: Path) -> str:
    return str(path).replace("\\", "/")


def _seen_by_bash(path: Path) -> str:
    """The spelling of ``path`` in bash (Git Bash writes C:/x as /c/x, and the temp folder as /tmp)."""
    out = subprocess.run([BASH, "-c", 'cd "$1" && pwd', "_", _posix(path)], capture_output=True, text=True)
    return out.stdout.strip()


@pytest.fixture
def mac_kit(tmp_path):
    """A kit with the two real .command and a fake Python, a HOME and the stand-ins of macOS."""
    kit = tmp_path / "Mon kit"
    support = kit / "support"
    (support / "wheels").mkdir(parents=True)
    (support / "python").mkdir()
    for name in (LAUNCH, REPORT):
        bm._write(MAC / name, kit / name)
    (support / "version.txt").write_text("9.99\n", encoding="utf-8")
    (support / "requirements.txt").write_text("pymupdf==2.1\n", encoding="utf-8")
    (support / "lancer.py").write_text("", encoding="utf-8")
    (kit / "Fiche d'essai.txt").write_text("[x] 1.\n", encoding="utf-8")
    archive = support / "python" / "cpython-3.12.16+20261124-aarch64-apple-darwin-install_only.tar.gz"
    with tarfile.open(archive, "w:gz") as tar:
        data = FAKE_PYTHON.encode()
        info = tarfile.TarInfo("python/bin/python3")
        info.size, info.mode = len(data), 0o755
        tar.addfile(info, io.BytesIO(data))
    stubs = tmp_path / "stubs"
    stubs.mkdir()
    for name, body in STUBS.items():
        (stubs / name).write_bytes(f"#!/bin/bash\n{body}\n".encode())
    home = tmp_path / "home"
    home.mkdir()
    log = tmp_path / "appels.txt"
    env = {**os.environ, "EDITEUR_PDF_KIT_PATH": _seen_by_bash(stubs), "HOME": _posix(home),
           "STUB_LOG": _posix(log), "STUB_MACOS": "14.5", "STUB_ARCH": "arm64",
           "STUB_PY": _posix(Path(sys.executable)), "TMPDIR": _posix(tmp_path / "tmpdir")}
    (tmp_path / "tmpdir").mkdir()
    env.pop("PYTHONPATH", None)

    def run(script: str, **extra):
        out = subprocess.run([BASH, _posix(kit / script)], env={**env, **extra}, capture_output=True,
                             timeout=120, stdin=subprocess.DEVNULL)
        calls = log.read_text(encoding="utf-8").splitlines() if log.is_file() else []
        log.unlink(missing_ok=True)
        return out.returncode, out.stdout.decode("utf-8", "replace"), calls

    return kit, home, run


@needs_bash
def test_the_bash_of_the_two_command_files_parses(tmp_path):
    for name in (LAUNCH, REPORT):
        bm._write(MAC / name, tmp_path / name)   # as the kit holds it (LF even from a CRLF checkout)
        out = subprocess.run([BASH, "-n", _posix(tmp_path / name)], capture_output=True, text=True)
        assert out.returncode == 0, out.stderr


@needs_bash
def test_the_first_launch_installs_inside_the_kit_offline_then_starts_the_editor(mac_kit):
    kit, home, run = mac_kit
    code, out, calls = run(LAUNCH)
    assert code == 0, out
    k = _seen_by_bash(kit)
    assert f"xattr -dr com.apple.quarantine {k}" in calls
    pip = [c for c in calls if " -m pip " in c]
    assert len(pip) == 1, calls
    assert pip[0].startswith("python3 -s -m pip install --no-index --no-deps "
                             f"--find-links {k}/support/wheels "
                             f"-r {k}/support/requirements.txt |"), pip
    assert "--target" not in pip[0]   # into the Python of the kit (B20)
    assert "NOUSERSITE=1" in pip[0] and "NOCACHE=1" in pip[0]
    # the last call: the update asked in « À propos », once the editor ended (tests/test_maj_mac.py)
    assert [c for c in calls if "lancer.py --poser-mise-a-jour" in c] == calls[-1:]
    start = [c for c in calls if "lancer.py" in c and "--poser-mise-a-jour" not in c]
    assert start == [f"python3 -s {k}/support/lancer.py | PYTHONPATH= | NOUSERSITE=1 | NOCACHE=1"], calls
    assert (kit / "support" / "runtime" / "arm64" / "pret.txt").is_file()
    assert "Premier lancement" in out
    # nothing outside the folder of the kit: the HOME is still empty
    assert list(home.rglob("*")) == []
    assert sorted(p.name for p in kit.iterdir()) == sorted(
        [LAUNCH, REPORT, "Fiche d'essai.txt", "journaux", "support"])
    # the second launch starts at once, without installing again
    code, out, calls = run(LAUNCH)
    assert code == 0 and not [c for c in calls if " -m pip " in c] and len(
        [c for c in calls if "lancer.py" in c and "--poser-mise-a-jour" not in c]) == 1, calls
    assert "Premier lancement" not in out
    log = (kit / "journaux" / "editeur.log").read_text(encoding="utf-8")
    assert log.count("PurePDF 9.99") == 2 and "macOS 14.5, processeur arm64" in log


@needs_bash
@pytest.mark.parametrize("arch, macos, rosetta, said", [
    ("x86_64", "14.5", "", "processeur Intel"),
    ("arm64", "12.7.4", "", "macOS 13 (Ventura)"),
])
def test_an_intel_mac_or_an_old_macos_is_told_so_and_nothing_runs(mac_kit, arch, macos, rosetta, said):
    kit, home, run = mac_kit
    code, out, calls = run(LAUNCH, STUB_ARCH=arch, STUB_MACOS=macos, STUB_ROSETTA=rosetta)
    assert code == 1 and said in out
    assert [c for c in calls if c.startswith("osascript")] and not [c for c in calls if c.startswith("python3")]
    assert not (kit / "support" / "runtime").exists()


@needs_bash
def test_a_terminal_under_rosetta_on_an_apple_processor_runs_the_apple_python(mac_kit):
    kit, home, run = mac_kit
    code, out, calls = run(LAUNCH, STUB_ARCH="x86_64", STUB_ROSETTA="1")
    assert code == 0 and (kit / "support" / "runtime" / "arm64" / "pret.txt").is_file(), out


@needs_bash
def test_the_report_gathers_logs_system_and_sheet_and_never_a_pdf(mac_kit):
    kit, home, run = mac_kit
    (kit / "journaux").mkdir()
    (kit / "journaux" / "editeur.log").write_text("ouvert facture.pdf\n", encoding="utf-8")
    (kit / "journaux" / "facture.pdf").write_bytes(b"%PDF-1.7 secret")
    (kit / "journaux" / "Copie.PDF").write_bytes(b"%PDF-1.7 secret")
    (kit / "perso.pdf").write_bytes(b"%PDF-1.7 secret")
    reports = home / "Library" / "Logs" / "DiagnosticReports"
    reports.mkdir(parents=True)
    (reports / "python3.12-2026-11-26-101010.ips").write_text("crash", encoding="utf-8")
    (reports / "Safari-2026-11-26.ips").write_text("other", encoding="utf-8")
    code, out, calls = run(REPORT)
    assert code == 0, out
    zips = sorted(kit.glob("Releve-PurePDF_*.zip"))
    assert len(zips) == 1
    with zipfile.ZipFile(zips[0]) as z:
        names = sorted(n.split("/", 1)[1] for n in z.namelist() if not n.endswith("/"))
        system = next(z.read(n) for n in z.namelist() if n.endswith("systeme.txt")).decode("utf-8")
        blob = b"".join(z.read(n) for n in z.namelist() if not n.endswith("/"))
    assert names == ["Fiche d'essai.txt", "journaux/editeur.log",
                     "plantages/python3.12-2026-11-26-101010.ips", "systeme.txt"]
    assert b"%PDF" not in blob
    assert "ProductVersion:\t14.5" in system and "uname -m) : arm64" in system and "Apple M2" in system
    assert [c for c in calls if c.startswith("open -R")]
    assert not list((kit.parent / "tmpdir").iterdir())


# ---- the kit built in versions/mac -----------------------------------------------------------

def _built_kit() -> Path:
    """The kit named by ``EDITEUR_PDF_MAC_KIT`` (a trial build), else that of ``versions/mac``."""
    if os.environ.get("EDITEUR_PDF_MAC_KIT"):
        return Path(os.environ["EDITEUR_PDF_MAC_KIT"])
    stem = bm.kit_stem(ROOT)
    for folder in [ROOT, *ROOT.parents]:
        target = folder / "versions" / "mac" / f"{stem}.zip"
        if target.is_file():
            return target
    pytest.skip(f"{stem}.zip is not built yet (packaging/build_mac.py)")


def test_the_built_kit_holds_the_editor_its_python_and_its_wheels(tmp_path):
    target = _built_kit()
    stem = target.stem
    with zipfile.ZipFile(target) as z:
        infos = {i.filename: i for i in z.infolist()}
        files = {n[len(stem) + 1:]: i for n, i in infos.items() if not n.endswith("/")}
        assert all(n.startswith(stem + "/") for n in infos)
        for name in (LAUNCH, REPORT):
            assert files[name].external_attr >> 16 == 0o100755, name
            assert b"\r" not in z.read(f"{stem}/{name}")
        assert {n for n, i in files.items() if i.external_attr >> 16 & 0o111} == {LAUNCH, REPORT}
        for name in ("LISEZMOI.txt", "Fiche d'essai.txt", "support/lancer.py", "support/requirements.txt",
                     "support/app/__init__.py", "support/app/__main__.py", "support/app/static/mac.js",
                     "support/app/static/core.js", "support/tessdata/fra.traineddata",
                     "support/tessdata/eng.traineddata"):
            assert name in files, name
        assert b"\r" not in z.read(f"{stem}/support/lancer.py")
        assert not [n for n in files if "__pycache__" in n or n.endswith((".pyc", ".pdf"))]
        assert z.read(f"{stem}/support/version.txt").decode().strip() == bm.names.app_version(ROOT)
        assert z.read(f"{stem}/support/requirements.txt") == (ROOT / "requirements" / "mac.txt").read_bytes(
            ).replace(b"\r\n", b"\n")
        for arch in bm.ARCHES:
            data = z.read(f"{stem}/support/python/{bm.python_archive(arch)}")
            assert hashlib.sha256(data).hexdigest() == bm.ARCHES[arch][1]
        wheels = tmp_path / "wheels"
        wheels.mkdir()
        for n in files:
            if n.startswith("support/wheels/"):
                (wheels / Path(n).name).write_bytes(z.read(f"{stem}/{n}"))
    pins = bm.read_requirements()
    assert len(list(wheels.glob("*.whl"))) == len(pins)
    for arch in bm.ARCHES:
        assert bm.check_wheels(wheels, arch) == []
    sums = (target.parent / "SHA256SUMS.txt").read_text(encoding="utf-8")
    assert f"{bm.sha256(target)}  {target.name}\n" in sums

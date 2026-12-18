"""Helpers of the tests that build and drive the frozen EditeurPDF.exe (step 06).

Shared by test_e06_executable.py and the tests of its defects (B01, B04). The
executable is built by ``packaging/build.py`` of the copy under test into
``<main repository>/tmp/exe-e06/EditeurPDF`` (never in the copy), only when the
fingerprint of the sources differs from the one written in that folder. Each test
copies the built folder into a new folder of that ``tmp/`` and launches the copy
with a cleaned environment: PATH reduced to the folders of Windows, no PYTHONHOME,
PYTHONPATH, VIRTUAL_ENV, EDITEUR_PDF_TESSDATA nor EDITOR_CDP_PORT. The WebView2
debugging port is given by WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS, set here; the
executable opens none of itself. The window is closed as its close button does,
and the process tree started here is killed as a last resort.

B04 (decision of the human, 2026-11-14): Smart App Control blocks the unsigned
EditeurPDF.exe on this PC, and the editor is delivered there by the launcher
``.venv\\Scripts\\pythonw.exe -m app`` (test_e06_lanceur.py, which uses ``start``,
``window``, ``close`` and ``family`` of this module). The tests that launch the exe
carry a non strict xfail (raises=BlockedByWindows): the verdict of Windows on the exe
is not stable (refused once, then let run, on 2026-11-14). The refusal (WinError 4551,
at the build or at the launch) is raised as ``BlockedByWindows``, and nowhere else;
it is no AssertionError, so a test of an exe that Windows lets run has to pass in
full, and any other failure (an assertion, Playwright, ``BuildFailed`` for the build)
stays red.
"""

from __future__ import annotations

import contextlib
import ctypes
import importlib.util
import json
import os
import re
import secrets
import shutil
import socket
import subprocess
import sys
import time
import urllib.request
from ctypes import wintypes
from pathlib import Path

import psutil
import pytest

COPY = Path(__file__).resolve().parents[2]
TITLE = "PurePDF"  # the <title> of the page
# The title of the window carries the version of app/__init__.py (commit 9f6453b).
_VERSION = re.search(r'__version__\s*=\s*"([^"]+)"',
                     (COPY / "app" / "__init__.py").read_text(encoding="utf-8")).group(1)
WINDOW_TITLE = f"PurePDF v{_VERSION}"

# Not a skip once the variable is set: then anything missing fails.
exe_only = pytest.mark.skipif(os.environ.get("EDITEUR_PDF_TEST_EXE") != "1",
                              reason="set EDITEUR_PDF_TEST_EXE=1 to build and drive EditeurPDF.exe")

_spec = importlib.util.spec_from_file_location("e06_build", COPY / "packaging" / "build.py")
build = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(build)


class BlockedByWindows(Exception):
    """Smart App Control refused EditeurPDF.exe (WinError 4551): expected on this PC (B04)."""


class BuildFailed(RuntimeError):
    """The build failed for another reason than the refusal of Windows: never expected."""


def _main_root() -> Path:
    """The folder holding the .git shared by every worktree of the repository."""
    out = subprocess.run(["git", "-C", str(COPY), "rev-parse", "--git-common-dir"],
                         capture_output=True, text=True, check=True).stdout.strip()
    common = Path(out)
    if not common.is_absolute():
        common = COPY / common
    return Path(os.path.normpath(common)).parent


EXE_ROOT = _main_root() / "tmp" / "exe-e06"
BUILT = EXE_ROOT / "PurePDF"


def run_build(root: Path, dist: Path, *args: str, accepted: tuple[int, ...] = (0,)) -> subprocess.CompletedProcess:
    """``packaging/build.py`` of ``root`` into ``dist``; another exit code than ``accepted``
    fails with the end of its output (the French message of a refusal by Windows included):
    ``BlockedByWindows`` for the exit code of a refusal, ``BuildFailed`` for any other."""
    EXE_ROOT.mkdir(parents=True, exist_ok=True)
    done = subprocess.run([sys.executable, str(root / "packaging" / "build.py"), "--dist", str(dist), *args],
                          cwd=str(EXE_ROOT), capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=1800, env={**os.environ, "PYTHONIOENCODING": "utf-8"})
    if done.returncode not in accepted:
        error = BlockedByWindows if done.returncode == build.REFUSED_EXIT else BuildFailed
        raise error(f"build.py failed (code {done.returncode}):\n" + (done.stdout + done.stderr)[-4000:])
    return done


# A refusal of Windows for a fingerprint, kept for the session: the next module
# needing the build gets the same refusal without a new build of the same code.
_REFUSED: dict[str, BlockedByWindows] = {}


@pytest.fixture(scope="module")
def built() -> Path:
    """The built folder, rebuilt when the sources of the copy changed since the last build."""
    wanted = build.fingerprint(COPY)
    if wanted in _REFUSED:
        raise BlockedByWindows(str(_REFUSED[wanted]))
    mark = BUILT / build.FINGERPRINT_FILE
    if not (mark.is_file() and mark.read_text(encoding="ascii").strip() == wanted):
        try:
            run_build(COPY, BUILT)
        except BlockedByWindows as exc:
            _REFUSED[wanted] = exc
            raise
    if mark.read_text(encoding="ascii").strip() != wanted:
        raise BuildFailed("the build is not of this code")
    # Packages of the .venv that app never imports stay out of the bundle.
    internal = BUILT / "_internal"
    stowaways = [n for n in ("pymupdf4llm", "pymupdf_layout", "onnxruntime", "pytest", "playwright")
                 if (internal / n).exists()]
    if stowaways:
        raise BuildFailed(f"packages that app never imports are in the bundle: {stowaways}")
    return BUILT


@pytest.fixture
def run_dir(built):
    """A new copy of the built folder (outside the copy under test), removed at the end."""
    folder = EXE_ROOT / ("run-" + secrets.token_hex(4))
    shutil.copytree(built, folder / "PurePDF")
    yield folder
    for _ in range(20):
        shutil.rmtree(folder, ignore_errors=True)
        if not folder.exists():
            break
        time.sleep(0.5)


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


_DROPPED = {"PYTHONHOME", "PYTHONPATH", "VIRTUAL_ENV", "EDITEUR_PDF_TESSDATA", "EDITOR_CDP_PORT",
            "EDITOR_CDP_USER_DATA", "WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS",
            "WEBVIEW2_USER_DATA_FOLDER"}


def clean_env(**extra: str) -> dict:
    env = {k: v for k, v in os.environ.items()
           if k.upper() not in _DROPPED and not k.upper().startswith("PYTHON")}
    windows = os.environ.get("SystemRoot", r"C:\Windows")
    env["PATH"] = ";".join([windows + r"\System32", windows, windows + r"\System32\Wbem",
                            windows + r"\System32\WindowsPowerShell\v1.0"])
    assert shutil.which("python", path=env["PATH"]) is None
    env.update(extra)
    return env


def start(command, cwd: Path, *, cdp_port: int | None = None, data: Path | None = None,
          **popen) -> subprocess.Popen:
    """``command`` (a list, or a string given as is to CreateProcess) in ``cwd``, cleaned env.

    With ``cdp_port``, WebView2 opens that debugging port and keeps its data in
    ``data`` (default ``cwd/wv2``), never in the profile of the user.
    """
    extra = {}
    if cdp_port is not None:
        extra = {"WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS": f"--remote-debugging-port={cdp_port}",
                 "WEBVIEW2_USER_DATA_FOLDER": str(data or Path(cwd) / "wv2")}
    return subprocess.Popen(command, cwd=str(cwd), env=clean_env(**extra), **popen)


def launch(folder: Path, *args: str, cdp_port: int | None = None, **popen) -> subprocess.Popen:
    """``PurePDF_v<version>.exe`` (``build.EXE``) of ``folder``; a refusal of Windows raises ``BlockedByWindows`` (B04).

    Smart App Control blocks the unsigned exe on this PC; nothing tries another
    build to get past it (decision of the human, 2026-11-14).
    """
    try:
        return start([str(folder / "PurePDF" / build.EXE), *args], folder,
                     cdp_port=cdp_port, data=folder / "wv2", **popen)
    except OSError as exc:
        if getattr(exc, "winerror", None) != build.BLOCKED_BY_POLICY:
            raise
        raise BlockedByWindows(
            "Windows (Smart App Control) blocked EditeurPDF.exe on this PC (WinError 4551): "
            "B04, the editor is delivered here by the pythonw launcher") from exc


def family(proc: subprocess.Popen) -> list[psutil.Process]:
    try:
        root = psutil.Process(proc.pid)
        return [root, *root.children(recursive=True)]
    except psutil.NoSuchProcess:
        return []


def windows_of(pids: set[int]) -> list[tuple[int, str]]:
    user32 = ctypes.windll.user32
    found = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def callback(hwnd, _lparam):
        owner = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
        if owner.value in pids and user32.IsWindowVisible(hwnd):
            buffer = ctypes.create_unicode_buffer(256)
            user32.GetWindowTextW(hwnd, buffer, 256)
            found.append((hwnd, buffer.value))
        return True

    user32.EnumWindows(callback, 0)
    return found


def close(proc: subprocess.Popen) -> None:
    """WM_CLOSE to the visible windows of the process, as the close button does; exit code 0."""
    windows = windows_of({p.pid for p in family(proc)})
    assert windows, "no visible window to close"
    for hwnd, _title in windows:
        ctypes.windll.user32.PostMessageW(hwnd, 0x0010, 0, 0)
    assert proc.wait(timeout=30) == 0


def kill(proc: subprocess.Popen) -> None:
    """Last resort: the process started here and its children only."""
    members = family(proc)
    for member in members:
        with contextlib.suppress(psutil.NoSuchProcess):
            member.kill()
    psutil.wait_procs(members, timeout=15)


def no_exe_left(folder: Path) -> None:
    left = []
    for p in psutil.process_iter(["name", "exe"]):
        with contextlib.suppress(psutil.Error):
            if p.info["exe"] and Path(p.info["exe"]).is_relative_to(folder):
                left.append((p.pid, p.info["name"]))
    assert not left, f"processes left from {folder}: {left}"


def listening(proc: subprocess.Popen) -> list[tuple[str, int, str]]:
    found = []
    for member in family(proc):
        with contextlib.suppress(psutil.Error):
            for c in member.net_connections(kind="inet"):
                if c.status == psutil.CONN_LISTEN:
                    found.append((c.laddr.ip, c.laddr.port, member.name()))
    return found


def outgoing(proc: subprocess.Popen, names: tuple[str, ...] = ()) -> list:
    """Connections to anything but the loopback address: of the process started, and of
    its descendants named ``names`` (the Python child of a venv's pythonw.exe)."""
    members = [psutil.Process(proc.pid)]
    members += [p for p in family(proc)[1:] if p.name().lower() in names]
    found = []
    for member in members:
        with contextlib.suppress(psutil.NoSuchProcess):
            conns = member.net_connections(kind="inet")
            found += [c for c in conns if c.raddr and c.raddr.ip not in ("127.0.0.1", "::1")]
    return found


@contextlib.contextmanager
def window(proc: subprocess.Popen, chromium, cdp_port: int):
    """The page of the editor in the window, by CDP through the Playwright of the session."""
    deadline = time.monotonic() + 90
    targets = []
    while time.monotonic() < deadline and not targets:
        assert proc.poll() is None, f"the editor stopped (code {proc.returncode})"
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{cdp_port}/json/list", timeout=2) as r:
                targets = [t for t in json.load(r) if t.get("url", "").startswith("http://127.0.0.1:")]
        except OSError:
            time.sleep(0.5)
    assert targets, "no page of the editor on the debugging port given by the variable"
    cdp = chromium.connect_over_cdp(f"http://127.0.0.1:{cdp_port}", timeout=20000)
    try:
        # Playwright may attach the page a moment after the connection (seen once in the
        # whole suite): wait for it, letting Playwright handle its events meanwhile.
        deadline = time.monotonic() + 20
        while True:
            every = [p for c in cdp.contexts for p in c.pages]
            pages = [p for p in every if p.url.startswith("http://127.0.0.1:")]
            if pages or time.monotonic() > deadline:
                break
            if every:
                every[0].wait_for_timeout(250)
            elif cdp.contexts:
                with contextlib.suppress(Exception):
                    cdp.contexts[0].wait_for_event("page", timeout=1000)
            else:
                break
        assert pages, f"the page of the editor is not in the window: {[p.url for p in every]}"
        pages[0].wait_for_function("() => window.Editor && Editor.ready", timeout=30000)
        pages[0].evaluate("Editor.ready")
        yield pages[0]
    finally:
        cdp.close()

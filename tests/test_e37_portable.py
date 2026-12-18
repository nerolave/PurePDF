"""Step 37, points 1, 3 and 4 of the recipe: the editor on macOS, proved on this PC.

``sys.platform`` is made ``"darwin"`` for the length of a test (monkeypatch), and the
engine is asked what a Mac asks it:

* a path of macOS (``/Users/...``, a share mounted in ``/Volumes/...``) opens and saves as
  a local path, ``/dev`` stays refused; on Windows nothing changes. A path without its drive
  letter (``/Users/<me>/...``) reaches the same file of this PC on the current drive, so a
  real file opens and saves through the Mac rules;
* the replacement fonts (Arial, Times New Roman, Courier New) are looked for under their
  macOS names in the font folders of macOS, then fall back to the fonts of PyMuPDF;
* ``packaging/mac/lancer.py`` sends the preferences to ``~/Library/Application Support``.
"""

from __future__ import annotations

import importlib.util
import os
import shutil
import sys
from pathlib import Path

import pymupdf
import pytest

from app.engine import document, fonts, overlay
from app.engine.document import DocumentError

ROOT = Path(__file__).resolve().parents[1]
WIN_FONTS = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")


@pytest.fixture
def mac(monkeypatch):
    monkeypatch.setattr(sys, "platform", "darwin")


def _without_drive(path: Path) -> str:
    """``C:\\x\\y`` -> ``/x/y``: a POSIX path that Windows opens on the current drive."""
    drive, rest = os.path.splitdrive(str(path.resolve()))
    if drive and drive.upper() != os.path.splitdrive(os.getcwd())[0].upper():
        pytest.skip("the temporary folder is not on the current drive")
    return rest.replace("\\", "/")


# ---- paths ---------------------------------------------------------------------------------

@pytest.mark.parametrize("given, kept", [
    ("/Users/ami/Documents/facture.pdf", "/Users/ami/Documents/facture.pdf"),
    ("/Volumes/Partage/Compta/2026/relevé.pdf", "/Volumes/Partage/Compta/2026/relevé.pdf"),
    ("/Volumes/NAS/a/../b/./c.pdf", "/Volumes/NAS/b/c.pdf"),
    ("//Users/ami/x.pdf", "/Users/ami/x.pdf"),
    ("/Users/ami/C:\\nom.pdf", "/Users/ami/C:\\nom.pdf"),
])
def test_a_path_of_macos_is_kept_as_a_local_path(mac, given, kept):
    assert overlay.checked_path(given) == kept


@pytest.mark.parametrize("given", ["/dev/disk0", "/dev", "/Users/../dev/null", "/../../dev/fd/0",
                                   "relatif.pdf", "./a.pdf", "../a.pdf", "", "/Users/ami/a\x00.pdf",
                                   "C:\\Users\\ami\\a.pdf", "\\\\serveur\\partage\\a.pdf"])
def test_a_device_or_a_path_not_absolute_is_refused_on_a_mac(mac, given):
    with pytest.raises(DocumentError) as err:
        overlay.checked_path(given)
    assert err.value.code == "invalid_input"


WINDOWS_CASES = [  # (given, kept or None for refused): the rules of steps 20 and 25, unchanged
    ("C:/Users/a/b.pdf", "C:\\Users\\a\\b.pdf"),
    ("C:\\Users\\a\\..\\b.pdf", "C:\\Users\\b.pdf"),
    ("\\\\serveur\\partage\\a.pdf", "\\\\serveur\\partage\\a.pdf"),
    ("//serveur/partage/dossier/a.pdf", "\\\\serveur\\partage\\dossier\\a.pdf"),
    ("\\\\?\\C:\\Users\\a.pdf", "C:\\Users\\a.pdf"),
    ("\\\\?\\UNC\\serveur\\partage\\a.pdf", "\\\\serveur\\partage\\a.pdf"),
    ("/Users/ami/a.pdf", None), ("/Volumes/Partage/a.pdf", None), ("relatif.pdf", None),
    ("\\\\.\\PhysicalDrive0", None), ("\\\\?\\GLOBALROOT\\Device\\x", None), ("\\??\\C:\\a.pdf", None),
    ("\\\\serveur", None), ("\\\\.\\pipe\\x", None),
]


@pytest.mark.parametrize("given, kept", WINDOWS_CASES)
def test_on_windows_the_rules_of_paths_are_unchanged(given, kept):
    assert sys.platform == "win32"
    if kept is None:
        with pytest.raises(DocumentError):
            overlay.checked_path(given)
    else:
        assert overlay.checked_path(given) == kept


def test_a_relative_source_is_made_absolute_on_a_mac(mac, monkeypatch):
    monkeypatch.setattr(os.path, "abspath", lambda p: "/Users/ami/" + p)
    assert overlay.checked_source("doc.pdf") == "/Users/ami/doc.pdf"
    assert overlay.checked_source("/Volumes/X/doc.pdf") == "/Volumes/X/doc.pdf"


def test_a_real_pdf_opens_by_its_macos_path(tmp_path, mac):  # tmp_path first: pytest reads the platform
    source = tmp_path / "essai mac.pdf"
    doc = pymupdf.open()
    doc.new_page().insert_text((72, 72), "Bonjour le Mac")
    doc.save(source)
    doc.close()
    info = document.open_path(_without_drive(source))
    assert len(info["pages"]) == 1
    with pytest.raises(DocumentError):
        document.open_path("/dev/null")


# ---- fonts ---------------------------------------------------------------------------------

def test_the_font_folder_of_a_mac_is_that_of_macos(mac):
    assert overlay.windows_font_dir() == "/System/Library/Fonts/Supplemental"


def test_on_windows_the_font_folder_and_files_are_unchanged():
    assert overlay.windows_font_dir() == WIN_FONTS
    if os.path.isfile(os.path.join(WIN_FONTS, "arialbd.ttf")):
        assert fonts.font_file("sans", 1) == os.path.join(fonts.FONTS_DIR, "arialbd.ttf")


def test_the_replacement_fonts_are_found_under_their_macos_names(tmp_path, monkeypatch, mac):
    arial = os.path.join(WIN_FONTS, "arialbd.ttf")
    if not os.path.isfile(arial):
        pytest.skip("no Arial on this PC")
    system, user = tmp_path / "Supplemental", tmp_path / "Library" / "Fonts"
    system.mkdir()
    user.mkdir(parents=True)
    shutil.copy(arial, system / "Arial Bold.ttf")
    shutil.copy(os.path.join(WIN_FONTS, "times.ttf"), user / "Times New Roman.ttf")
    monkeypatch.setattr(fonts, "MAC_FONT_DIRS", (str(system), str(user)))
    assert fonts.font_file("sans", 1) == str(system / "Arial Bold.ttf")
    assert fonts.font_file("serif", 0) == str(user / "Times New Roman.ttf")
    assert fonts.font_file("sans", 0) is None
    plan = fonts.replacement("Été", fonts.FLAG_BOLD)
    assert plan.kind == "buffer" and plan.name == "Arial gras"
    assert fonts.replacement("Été", fonts.FLAG_SERIF).name == "Times New Roman"
    # a family macOS lacks falls back to the font of PyMuPDF, as on a PC without it
    plan = fonts.replacement("Été", fonts.FLAG_MONO)
    assert plan.kind == "base14" and plan.code == "cour"
    assert fonts.MAC_FILES["mono"][3] == "Courier New Bold Italic.ttf"


# ---- the launcher of the kit ---------------------------------------------------------------

def _lancer():
    spec = importlib.util.spec_from_file_location("lancer_e37", ROOT / "packaging" / "mac" / "lancer.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_launcher_sends_the_preferences_to_application_support(monkeypatch, tmp_path):
    lancer = _lancer()
    monkeypatch.setattr(sys, "argv", ["lancer.py"])
    monkeypatch.setattr(sys, "path", list(sys.path))
    monkeypatch.chdir(tmp_path)
    env = {}
    lancer.prepare(env, Path("/Users/ami"))
    assert env["APPDATA"] == str(Path("/Users/ami") / "Library" / "Application Support")
    assert Path.cwd() == lancer.SUPPORT
    env = {"APPDATA": "ailleurs"}
    lancer.prepare(env, Path("/Users/ami"))
    assert env["APPDATA"] == "ailleurs"


# ---- the window and its children (point 1) ---------------------------------------------------

class _FakeProc:
    """What ``subprocess.Popen`` gives, without a process: an output already at its end."""

    def __init__(self, command, **kwargs):
        import io

        self.command, self.kwargs = command, kwargs
        self.pid = 4242
        self.stdin, self.stdout = io.BytesIO(), io.BytesIO(b"")
        self.killed = False

    def poll(self):
        return 0 if self.killed else None

    def kill(self):
        self.killed = True

    def wait(self, timeout=None):
        return 0


@pytest.fixture
def no_windows_call(monkeypatch):
    """Any call of the Windows API fails the test."""
    import ctypes

    def refused(*_a, **_k):
        raise AssertionError("a Windows call on a Mac")

    monkeypatch.setattr(ctypes, "WinDLL", refused, raising=False)
    monkeypatch.setattr(ctypes, "windll", type("NoWindll", (), {"__getattr__": lambda s, n: refused()})(),
                        raising=False)


def test_on_a_mac_the_child_leads_its_own_group_and_is_ended_by_killpg(monkeypatch, mac, no_windows_call):
    from app import window

    started, killed = [], []
    monkeypatch.setattr(window.subprocess, "Popen", lambda cmd, **kw: started.append(_FakeProc(cmd, **kw))
                        or started[-1])
    monkeypatch.setattr(os, "killpg", lambda group, sig: killed.append((group, sig)), raising=False)
    engine = window._Engine()
    assert isinstance(engine._job, window._Group)
    engine.launch()
    proc = started[0]
    assert proc.kwargs["start_new_session"] is True and proc.kwargs["creationflags"] == 0
    assert proc.command[0] == sys.executable and "--child" in proc.command
    assert engine._job.group == 4242
    engine.stop(wait=0)
    assert killed == [(4242, getattr(__import__("signal"), "SIGKILL", 9))] and proc.killed
    assert engine._job.group is None
    # a group already ended is no error
    monkeypatch.setattr(os, "killpg", lambda g, s: (_ for _ in ()).throw(ProcessLookupError()), raising=False)
    engine._job.group = 4242
    engine._job.terminate()


def test_on_a_mac_no_handle_of_windows_is_read_and_cocoa_is_preloaded(monkeypatch, mac, no_windows_call):
    import builtins

    from app import window

    monkeypatch.setattr(sys, "stdin", None)
    assert window._std_fd(0) is None
    window._bring_forward(type("W", (), {"restore": lambda self: None})())
    window._say_failure(RuntimeError("x"))
    asked = []
    real_import = builtins.__import__

    def record(name, *args, **kwargs):
        if name.startswith("webview.platforms"):
            asked.append(name)
            raise ImportError(name)
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", record)
    window._preload_window_platform()
    assert asked == ["webview.platforms.cocoa"]


def test_on_windows_the_child_keeps_its_job_object_and_no_console(monkeypatch):
    from app import window

    assert sys.platform == "win32"
    started, adopted = [], []
    monkeypatch.setattr(window.subprocess, "Popen", lambda cmd, **kw: started.append(_FakeProc(cmd, **kw))
                        or started[-1])
    monkeypatch.setattr(window._Job, "adopt", lambda self, proc: adopted.append(proc) or True)
    engine = window._Engine()
    assert isinstance(engine._job, window._Job)
    engine.launch()
    proc = started[0]
    assert proc.kwargs["creationflags"] == window.subprocess.CREATE_NO_WINDOW | 0x4
    assert "start_new_session" not in proc.kwargs and adopted == [proc]
    monkeypatch.setattr(window._Job, "terminate", lambda self: None)
    engine.stop(wait=0)

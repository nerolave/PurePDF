"""Step 76, points 3 and 4 in the real window: the start window shows first, takes no keyboard,
and leaves the place to the editor at its first page.

Skipped unless EDITOR_TEST_REAL_WINDOW=1: it opens real windows on the desktop."""

from __future__ import annotations

import contextlib
import ctypes
import os
import subprocess
import sys
import time
from ctypes import wintypes
from pathlib import Path

import psutil
import pytest

from fixtures import e01_pdfs

ROOT = Path(__file__).resolve().parents[2]

pytestmark = pytest.mark.skipif(os.environ.get("EDITOR_TEST_REAL_WINDOW") != "1",
                                reason="set EDITOR_TEST_REAL_WINDOW=1 to drive the real window")


def _family(proc) -> set[int]:
    with contextlib.suppress(psutil.NoSuchProcess):
        return {proc.pid, *(c.pid for c in psutil.Process(proc.pid).children(recursive=True))}
    return set()


def _windows(proc) -> dict[str, int]:
    """The visible windows of the application: the start window, and the editor by its title."""
    user32, pids, found = ctypes.windll.user32, _family(proc), {}

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def see(hwnd, _):
        owner, text = wintypes.DWORD(), ctypes.create_unicode_buffer(256)
        user32.GetWindowThreadProcessId(wintypes.HWND(hwnd), ctypes.byref(owner))
        if owner.value in pids and user32.IsWindowVisible(wintypes.HWND(hwnd)):
            user32.GetClassNameW(wintypes.HWND(hwnd), text, 256)
            if text.value == "PurePDF.Demarrage":
                found["start"] = hwnd
            else:
                user32.GetWindowTextW(wintypes.HWND(hwnd), text, 256)
                if "PurePDF" in text.value:
                    found["editor"] = hwnd
        return True

    user32.EnumWindows(see, 0)
    return found


def _end(proc) -> None:
    for pid in _family(proc):
        with contextlib.suppress(psutil.NoSuchProcess):
            psutil.Process(pid).terminate()


def _start(tmp_path, *arguments):
    env = dict(os.environ, EDITOR_CDP_USER_DATA=str(tmp_path / "wv2"), PYTHONPATH=str(ROOT))
    del env["EDITOR_SPLASH"]
    run_dir = tmp_path / "cwd"
    run_dir.mkdir(exist_ok=True)
    return subprocess.Popen([sys.executable, "-P", "-m", "app", *map(str, arguments)], cwd=run_dir, env=env,
                            creationflags=subprocess.CREATE_NO_WINDOW)


def follow_the_opening(proc) -> None:
    """From the launch to the end: the start window, then the editor alone, closed at the end."""
    user32 = ctypes.windll.user32
    try:
        order, deadline = [], time.monotonic() + 60
        while time.monotonic() < deadline:
            assert proc.poll() is None, "the application stopped"
            seen = _windows(proc)
            order += [name for name in seen if name not in order]
            if "start" in seen:
                assert user32.GetForegroundWindow() != seen["start"], "the start window took the keyboard"
            elif "start" in order and "editor" in seen:
                break
            time.sleep(0.02)
        assert order == ["start", "editor"], order
        # gone for good, and the window of the editor is there to be used
        time.sleep(1)
        assert set(_windows(proc)) == {"editor"}
        user32.PostMessageW(wintypes.HWND(_windows(proc)["editor"]), 0x0010, 0, 0)  # WM_CLOSE
        assert proc.wait(timeout=30) == 0
    finally:
        _end(proc)


def test_the_start_window_comes_first_and_leaves_the_place_to_the_editor(tmp_path):
    pdf = tmp_path / "facture.pdf"
    pdf.write_bytes(e01_pdfs.simple_pdf())
    follow_the_opening(_start(tmp_path, pdf))


def test_a_file_given_to_the_window_in_place_shows_no_start_window(tmp_path):
    pdf = tmp_path / "facture.pdf"
    pdf.write_bytes(e01_pdfs.simple_pdf())
    first = _start(tmp_path)
    try:
        deadline = time.monotonic() + 60
        while set(_windows(first)) != {"editor"}:
            assert first.poll() is None and time.monotonic() < deadline
            time.sleep(0.1)
        second = _start(tmp_path, pdf)
        while second.poll() is None:
            assert "start" not in _windows(second) and time.monotonic() < deadline + 60
            time.sleep(0.02)
        assert second.returncode == 0
    finally:
        _end(first)

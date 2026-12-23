"""Fix of the Mac kit 1.44: the engine loaded MuPDF by its Windows name and stopped at the start.

The relevé of a Mac M3 (2026-12-21) shows the engine child ending on ``mupdfcpp64.dll (no such
file)``: ``app/engine/javascript.py`` named the Windows file on every system. Each wheel of
PyMuPDF 2.1 holds its C library under another name; the names asked must be those of the wheel.
"""
import zipfile
from pathlib import Path

import pytest

from app.engine import javascript

ROOT = Path(__file__).resolve().parents[1]
MAC_WHEELS = sorted((next((r for r in (ROOT, *ROOT.parents) if (r / "tmp" / "mac-cache").is_dir()), ROOT) / "tmp" / "mac-cache" / "wheels").glob("pymupdf-*-macosx_*_arm64.whl"))


def test_each_system_asks_its_own_file_name():
    assert javascript._library_names("win32") == ("mupdfcpp64.dll",)
    assert javascript._library_names("darwin") == ("libmupdf.dylib",)
    assert javascript._library_names("linux") == ("libmupdf.so",)


@pytest.mark.skipif(not MAC_WHEELS, reason="no Mac wheel of PyMuPDF in tmp/mac-cache (build_mac.py fills it)")
def test_the_mac_wheel_holds_the_file_asked_on_a_mac():
    names = {Path(n).name for n in zipfile.ZipFile(MAC_WHEELS[-1]).namelist()}
    assert set(javascript._library_names("darwin")) <= names, sorted(n for n in names if "mupdf" in n)


def test_the_library_found_on_this_pc_holds_the_event_functions():
    lib = javascript._library()
    assert lib.pdf_set_doc_event_callback and lib.pdf_access_alert_event

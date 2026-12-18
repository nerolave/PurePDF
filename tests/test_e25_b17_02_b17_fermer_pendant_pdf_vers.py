"""Step 25, B17 (02/B17): closing during « PDF vers images » leaves each page already rendered
in a ``.~*.tmp`` file of the folder chosen.

Defect: ``convert.pdf_to_images`` rendered every page into a temporary file of the target
folder before replacing the first target: a process stopped meanwhile (window closed,
TerminateProcess) left one clear image per page rendered (36 files, 10.7 MB, of a PDF
protected by a password).

Expected: at most one temporary file at any time, as before the round of step 02 (B12,
reported), so a stop leaves at most one; a failure still changes no existing file (B10 of
step 02 and B16 of step 25).
"""

from __future__ import annotations

import os
import subprocess
import sys
import textwrap
import time
from pathlib import Path

import pytest

from app.engine import convert, document
from fixtures import e25_m3_pdfs as f

ROOT = Path(__file__).resolve().parents[1]
PAGES = 12


def _temps(folder: Path) -> list[str]:
    return sorted(p.name for p in folder.iterdir() if p.name.startswith(".~"))


def test_never_more_than_one_temporary_file(tmp_path, monkeypatch):
    document.open_bytes(f.words_pdf([f"page{n}" for n in range(PAGES)]), name="doc.pdf")
    seen = []
    real = convert.tempfile.mkstemp

    def mkstemp(*args, **kwargs):
        made = real(*args, **kwargs)
        seen.append(len(_temps(tmp_path)))
        return made

    monkeypatch.setattr(convert.tempfile, "mkstemp", mkstemp)
    info = convert.pdf_to_images(None, str(tmp_path / "img.png"), dpi=72)
    assert info["count"] == PAGES
    assert seen and max(seen) <= 1, f"temporary files present at each creation: {seen}"
    assert _temps(tmp_path) == []


CHILD = textwrap.dedent("""
    import sys, time
    sys.path[:0] = [{tests!r}, {root!r}]
    import pymupdf
    from app.engine import convert, document
    from fixtures import e25_m3_pdfs as f
    document.open_bytes(f.words_pdf(["page%d" % n for n in range({pages})]), name="doc.pdf")
    real = pymupdf.Page.get_pixmap
    calls = []
    def get_pixmap(self, *args, **kwargs):
        calls.append(1)
        if len(calls) == 6:
            open({signal!r}, "w").close()
            time.sleep(600)
        return real(self, *args, **kwargs)
    pymupdf.Page.get_pixmap = get_pixmap
    convert.pdf_to_images(None, {target!r}, dpi=72)
""")


def test_a_stop_in_the_middle_leaves_at_most_one_temporary_file(tmp_path):
    out = tmp_path / "out"
    out.mkdir()
    signal = tmp_path / "signal"
    code = CHILD.format(tests=str(ROOT / "tests"), root=str(ROOT), pages=PAGES,
                        signal=str(signal), target=str(out / "img.png"))
    # The child gets the sys.path of this run (tests/conftest.py adds the .venv to it when
    # the Python of the machine runs the suite, as bugs.py vert does), so it imports pymupdf
    # whatever the interpreter.
    env = dict(os.environ, PYTHONPATH=os.pathsep.join(p for p in sys.path if p))
    proc = subprocess.Popen([sys.executable, "-c", code], cwd=str(tmp_path), env=env,
                            stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    try:
        deadline = time.monotonic() + 120
        while not signal.exists():
            if proc.poll() is not None:
                raise RuntimeError(f"the child ended early: {proc.stderr.read().decode(errors='replace')}")
            if time.monotonic() > deadline:
                raise RuntimeError("the child never reached the sixth page")
            time.sleep(0.05)
    finally:
        proc.kill()  # TerminateProcess, as a closed window stopped by the system
        proc.wait(timeout=30)
    left = _temps(out)
    assert len(left) <= 1, f"temporary files left after the stop: {left}"

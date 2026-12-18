"""Step 62, point 14 of the recipe: the built exe carries app/engine/exporter.py and its route.

The exe is run as a server only (``--serve 0``, no window), opens a PDF and exports it as
Markdown through ``/api/exporter/start`` then ``/api/exporter/progress``. Runs only when
EDITEUR_PDF_TEST_EXE=1, with the build and the refusal of Windows (B04) of
tests/fixtures/e06_exe_aides.py, as test_e32_executable_sans_setuptools.py.
"""

from __future__ import annotations

import time

import pytest

from fixtures import e06_exe_aides as aides
from fixtures import e62_pdfs as f
from fixtures.e06_exe_aides import BlockedByWindows, built, run_dir  # noqa: F401  (fixtures)
from test_e32_executable_sans_setuptools import B04, _Server
from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401

pytestmark = aides.exe_only


@pytest.mark.xfail(strict=False, raises=BlockedByWindows, reason=B04)
def test_exe_exports_a_pdf_as_markdown(run_dir):  # noqa: F811
    source = run_dir / "rapport.pdf"
    source.write_bytes(f.report_pdf())
    out = run_dir / "rapport.md"
    try:
        server = _Server(run_dir)
    except OSError as exc:
        if getattr(exc, "winerror", None) == aides.build.BLOCKED_BY_POLICY:
            raise BlockedByWindows(str(exc)) from exc
        raise
    try:
        server.call("/api/document/open-path", {"path": str(source)})
        server.call("/api/exporter/start", {"path": str(out), "format": "md"})
        deadline = time.monotonic() + 120
        while True:
            state = server.call("/api/exporter/progress", method="GET")
            if state["state"] != "running" or time.monotonic() > deadline:
                break
            time.sleep(0.2)
        assert state["state"] == "done", state
        text = out.read_text(encoding="utf-8")
        assert "# Rapport annuel" in text and "| Produit | Prix | Stock |" in text
        assert (run_dir / "rapport_images" / "p002_01.png").is_file()
    finally:
        server.close()
    aides.no_exe_left(run_dir)

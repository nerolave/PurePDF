"""B01 of step 76: the built exe shows the start window too.

Its images come from the bundle there, and a failure of the start window is only logged (the editor
must open without it): a bundle without them would leave every other test green.

Runs only when EDITEUR_PDF_TEST_EXE=1 and EDITOR_TEST_REAL_WINDOW=1: it opens the exe on the desktop.
"""

from __future__ import annotations

from fixtures import e01_pdfs
from fixtures import e06_exe_aides as aides
from fixtures.e06_exe_aides import built, run_dir  # noqa: F401  (fixtures)
from test_e76_fenetre_reelle import follow_the_opening
from test_e76_fenetre_reelle import pytestmark as real_window

pytestmark = [aides.exe_only, real_window]


# no xfail here: were the exe blocked by Windows (BlockedByWindows), this test would fall for that cause
def test_the_exe_shows_the_start_window_then_the_editor(run_dir, monkeypatch):  # noqa: F811
    pdf = run_dir / "facture.pdf"
    pdf.write_bytes(e01_pdfs.simple_pdf())
    monkeypatch.delenv("EDITOR_SPLASH")  # set for every test by conftest.py, passed on to the exe
    follow_the_opening(aides.launch(run_dir, str(pdf), cdp_port=aides.free_port()))
    aides.no_exe_left(run_dir)

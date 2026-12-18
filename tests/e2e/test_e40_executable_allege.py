"""Step 40, points 13 to 15 on the built exe: the folder without the video library of OpenCV nor
pymupdf/mupdf-devel, the licences still citing OpenCV and PyMuPDF, and the analysis of the tables
working in the exe run as a server only (``--serve 0``). « PDF vers Word » in the exe is proved by
the kept test tests/e2e/test_e32_executable_sans_setuptools.py, unchanged.

Runs only when EDITEUR_PDF_TEST_EXE=1: the build lives in tmp/exe-e06/ of the main repository,
shared by every copy (tests/fixtures/e06_exe_aides.py), and runs with the agreement of the lead.
"""

from __future__ import annotations

import pytest

from fixtures import e06_exe_aides as aides
from fixtures import e33_pdfs
from fixtures.e06_exe_aides import BlockedByWindows, built, run_dir  # noqa: F401  (fixtures)
from test_e32_executable_sans_setuptools import B04, _Server

pytestmark = aides.exe_only


def test_built_folder_has_neither_the_video_library_nor_mupdf_devel(built):  # noqa: F811
    internal = built / "_internal"
    # control: the packages themselves are there, so an empty search would prove nothing
    assert (internal / "cv2").is_dir() and (internal / "pymupdf").is_dir()
    assert any((internal / "pymupdf").glob("*.pyd")), list((internal / "pymupdf").iterdir())
    video = [p.name for p in (internal / "cv2").iterdir()
             if p.name.lower().startswith("opencv_videoio_ffmpeg") and p.suffix.lower() == ".dll"]
    assert video == []
    assert not [p for p in (internal / "pymupdf").iterdir() if p.name.lower() == "mupdf-devel"]


def test_built_licences_still_cite_opencv_and_pymupdf(built):  # noqa: F811
    text = (built / "LICENCES.txt").read_text(encoding="utf-8")
    lines = [line for line in text.splitlines() if line.startswith("  * ")]
    assert any("opencv" in line.lower() for line in lines), lines
    assert any(line.lower().startswith("  * pymupdf ") for line in lines), lines


@pytest.mark.xfail(strict=False, raises=BlockedByWindows, reason=B04)
def test_exe_finds_the_table_of_a_made_pdf(run_dir):  # noqa: F811
    pdf = run_dir / "tableau.pdf"
    pdf.write_bytes(e33_pdfs.table_pdf("lined"))
    try:
        server = _Server(run_dir)
    except OSError as exc:
        if getattr(exc, "winerror", None) == aides.build.BLOCKED_BY_POLICY:
            raise BlockedByWindows(str(exc)) from exc
        raise
    try:
        info = server.call("/api/document/open-path", {"path": str(pdf)})
        rev = info["revision"]
        reply = server.call(f"/api/selection/tables/0?rev={rev}", method="GET")
        rows = [[None if c is None else c["text"] for c in row] for row in reply["tables"][0]["rows"]]
        assert rows == e33_pdfs.LINED, reply
    finally:
        server.close()
    aides.no_exe_left(run_dir)

"""Step 32, point 2 of the recipe: the frozen exe built without setuptools.

``setuptools``, ``pkg_resources`` and ``_distutils_hack`` are excluded from the build
(packaging/EditeurPDF.spec), so PyInstaller no longer adds the run time hook
``pyi_rth_setuptools`` that imported setuptools at every start, in both processes.
What could miss without them is proved on the built exe, run as a server only
(``--serve 0``, no window): the OCR (recognition, then the correction of a word, which
runs the numpy functions of app/engine/ocr.py, imported on demand since step 32) and the
conversion to Word (pdf2docx, OpenCV, lxml, fontTools). test_e06_executable.py already
checks the OCR status in the window; it neither recognises nor corrects nor converts.

Runs only when EDITEUR_PDF_TEST_EXE=1; the build and the refusal of Windows (B04) are
those of tests/fixtures/e06_exe_aides.py.
"""

from __future__ import annotations

import http.client
import json
import re
import subprocess

import psutil
import pymupdf
import pytest

from fixtures import e05_pdfs
from fixtures import e06_exe_aides as aides
from fixtures.e06_exe_aides import BlockedByWindows, built, run_dir  # noqa: F401  (fixtures)

pytestmark = aides.exe_only

B04 = ("B04 : Windows peut bloquer l'exécutable non signé sur ce PC (verdict instable) ; "
       "livraison par le lanceur pythonw, décision de l'humain du 2026-11-14")


def _hooks(folder) -> list[str]:
    """Names of the run time hooks in the archive of the code (``PurePDF_v<version>.pkg``)."""
    from PyInstaller.archive.readers import CArchiveReader

    pkgs = sorted((folder / "PurePDF").glob("*.pkg"))
    assert len(pkgs) == 1, pkgs
    return sorted(name for name in CArchiveReader(str(pkgs[0])).toc if name.startswith("pyi_rth_"))


@pytest.mark.xfail(strict=False, raises=BlockedByWindows, reason=B04)
def test_build_has_no_setuptools_hook_nor_package(built):  # noqa: F811
    hooks = _hooks(built.parent)
    # the reading sees the hooks that stay (control: an empty list would prove nothing)
    assert "pyi_rth_inspect" in hooks, hooks
    assert "pyi_rth_setuptools" not in hooks, hooks
    internal = built / "_internal"
    assert [n for n in ("setuptools", "pkg_resources", "_distutils_hack")
            if (internal / n).exists()] == []


class _Server:
    """``PurePDF_v<version>.exe --serve 0`` of a run folder, called on 127.0.0.1."""

    def __init__(self, folder):
        self.proc = aides.start([str(folder / "PurePDF" / aides.build.EXE), "--serve", "0"], folder,
                                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                stdin=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW)
        line = self.proc.stdout.readline().decode("ascii", "replace").strip()
        found = re.match(r"http://127\.0\.0\.1:(\d+)/#token=(\S+)", line)
        assert found, f"no address line from the exe: {line!r}"
        self.port, self.token = int(found.group(1)), found.group(2)

    def call(self, path: str, body=None, method: str = "POST"):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=180)
        headers = {"X-Editor-Token": self.token, "Host": f"127.0.0.1:{self.port}"}
        data = None
        if body is not None:
            data = json.dumps(body).encode("utf-8")
            headers["Content-Type"] = "application/json"
        try:
            conn.request(method, path, body=data, headers=headers)
            reply = conn.getresponse()
            raw = reply.read()
        finally:
            conn.close()
        value = json.loads(raw) if raw[:1] in (b"{", b"[") else raw
        assert reply.status == 200, (path, reply.status, value)
        return value

    def close(self):
        # Only the server is killed. Its children (reading, tables) end by themselves when they see
        # it gone, a moment later: they are waited for, never killed, so the check that follows
        # (no_exe_left) still proves they end, without racing them (seen once on 2026-11-29).
        children = aides.family(self.proc)[1:]
        self.proc.kill()
        self.proc.wait(30)
        self.proc.stdout.close()
        psutil.wait_procs(children, timeout=15)


@pytest.mark.xfail(strict=False, raises=BlockedByWindows, reason=B04)
def test_exe_recognises_corrects_a_scanned_word_and_converts_to_word(run_dir):  # noqa: F811
    scan = run_dir / "scan.pdf"
    scan.write_bytes(e05_pdfs.gray_png_pdf())
    # "numéro" is the second word of the first line, written at (24, 50) in Arial 16
    font = pymupdf.Font(fontfile=e05_pdfs.ARIAL)
    x = 24 + font.text_length("Facture ", 16) + font.text_length("numéro", 16) / 2
    point = [x, 45]
    out = run_dir / "scan.docx"
    try:
        server = _Server(run_dir)
    except OSError as exc:
        if getattr(exc, "winerror", None) == aides.build.BLOCKED_BY_POLICY:
            raise BlockedByWindows(str(exc)) from exc
        raise
    try:
        server.call("/api/document/open-path", {"path": str(scan)})
        recognised = server.call("/api/ocr/recognise", {})
        revision = recognised["info"]["revision"]
        assert server.call("/api/ocr/locate", {"page": 0, "point": point})["text"] == "numéro"
        fixed = server.call("/api/ocr/fix", {"page": 0, "point": point, "text": "compte",
                                             "revision": revision})
        # ocr.fix checks itself that the old word is gone and the new text read once
        assert fixed["old"]["text"] == "numéro" and fixed["text"] == "compte", fixed
        assert fixed["info"]["revision"] > revision, fixed

        server.call("/api/convert/pdf-to-word", {"path": str(out), "overwrite": True})
        assert out.is_file() and out.read_bytes()[:2] == b"PK", "no .docx written"
    finally:
        server.close()
    aides.no_exe_left(run_dir)

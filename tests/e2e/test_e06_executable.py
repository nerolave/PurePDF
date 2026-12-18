"""Step 06, points 19 to 21: the frozen EditeurPDF.exe, driven in its real window.

Runs only when EDITEUR_PDF_TEST_EXE=1 (set by the proof of the step); then it
fails, never skips, when anything lacks. Building, the cleaned environment, the
debugging port, closing and the refusal of Windows: see tests/fixtures/e06_exe_aides.py.

B04 (decision of the human, 2026-11-14): Smart App Control blocks the unsigned exe on
this PC, at the launch of the build or at the launch of the test; the editor is
delivered here by the pythonw launcher (test_e06_lanceur.py). The verdict of Windows
is not stable, so each test here is a non strict xfail on that refusal only
(BlockedByWindows): when Windows lets the exe run the test has to pass, and any
other failure stays red.
"""

from __future__ import annotations

import re
import time
import urllib.request
from pathlib import Path

import pymupdf
import pytest
from playwright.sync_api import expect

from fixtures import e06_exe_aides as aides
from fixtures.e06_exe_aides import COPY, TITLE, WINDOW_TITLE, BlockedByWindows, built, run_dir  # noqa: F401  (fixtures)
from fixtures import e01_pdfs

pytestmark = aides.exe_only


_ROUTE = re.compile(r'@router\.(get|post)\("([^"]*)"\)\s*\n(?:async )?def \w+\(([^)]*)')


def _probes() -> dict[str, tuple[str, str]]:
    """For each route module of the copy: a GET route, else a POST route that reads a body.

    The POST is sent the JSON string "probe", which every body check refuses before
    any effect: an answer other than 404 or 405 says the module is in the server. A module
    whose every address holds a parameter (tableaux.py) is asked with 0, the first page.
    """
    probes = {}
    for source in sorted((COPY / "app" / "routes").glob("*.py")):
        if source.name.startswith("_"):
            continue
        text = source.read_text(encoding="utf-8")
        prefix = re.search(r'APIRouter\(prefix="([^"]*)"\)', text)
        routes = [(m, (prefix.group(1) if prefix else "") + p, params)
                  for m, p, params in _ROUTE.findall(text)]
        chosen = ([r for r in routes if r[0] == "get"] + [r for r in routes if "body" in r[2]])
        assert chosen, f"no route to probe in {source.name}"
        chosen.sort(key=lambda r: "{" in r[1])  # an address without a parameter first
        probes[source.stem] = (chosen[0][0], re.sub(r"\{[^}]*\}", "0", chosen[0][1]))
    return probes


@pytest.mark.xfail(strict=False, raises=BlockedByWindows, reason="B04 : Windows peut bloquer l'exécutable non signé sur ce PC (verdict instable) ; livraison par le lanceur pythonw, décision de l'humain du 2026-11-14")
def test_executable_opens_turns_saves_and_runs_the_ocr_on_its_own_languages(run_dir, browser):  # noqa: F811
    pdf = run_dir / "doc.pdf"
    pdf.write_bytes(e01_pdfs.multi_page_pdf())
    cdp_port = aides.free_port()
    proc = aides.launch(run_dir, str(pdf), cdp_port=cdp_port)
    try:
        with aides.window(proc, browser.browser_type, cdp_port) as page:
            server_port = int(re.match(r"http://127\.0\.0\.1:(\d+)/", page.url).group(1))
            expect(page.locator("#doc-name")).to_have_text("doc.pdf", timeout=20000)
            expect(page.locator("#doc-pages")).to_have_text("3 pages")

            # Every module of app.routes and every script of app/static is in the bundle.
            scripts = page.evaluate("Editor.api('/api/modules')")["scripts"]
            assert scripts == sorted(p.name for p in (COPY / "app" / "static").glob("*.js")
                                     if p.name != "core.js")
            answers = {}
            for module, (method, path) in _probes().items():
                answers[module] = page.evaluate(
                    "([m, p]) => Editor.api(p, m === 'get' ? {quiet: true}"
                    " : {method: 'POST', json: 'probe', quiet: true}).then(() => 200, e => e.status)",
                    [method, path])
            assert all(code not in (403, 404, 405) for code in answers.values()), answers

            # Step 02 in the page, then "Enregistrer" writes the file.
            page.get_by_role("button", name="Tourner à droite", exact=True).click()
            expect(page.locator(".messages")).to_contain_text("Rotation à droite", timeout=20000)
            expect(page.locator("#doc-modified")).to_be_visible()
            page.locator("#btn-save-menu").click()
            page.locator("#btn-save").click()
            expect(page.locator("#doc-modified")).to_be_hidden(timeout=20000)

            ocr = page.evaluate("Editor.api('/api/ocr/status')")
            assert ocr["available"] is True and ocr["missing"] == [] and ocr["variable"] is None, ocr
            assert Path(ocr["folder"]).resolve() == (run_dir / "PurePDF" / "tessdata").resolve()

            listening = aides.listening(proc)
            assert listening and all(ip == "127.0.0.1" for ip, _port, _name in listening), listening
            # the server of the document and the debugging port asked; besides them, only the spare
            # engine of step 34 (the next tab), in the executable itself, never a port of WebView2
            ports = {port for _ip, port, _name in listening}
            assert {server_port, cdp_port} <= ports, listening
            others = [(port, name) for _ip, port, name in listening if port not in (server_port, cdp_port)]
            assert len(others) <= 1 and all(name == aides.build.EXE for _port, name in others), listening
            for port, _name in others:  # an engine of the editor: it serves the page
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=5) as r:
                    assert f"<title>{TITLE}</title>" in r.read().decode("utf-8"), listening
            assert aides.outgoing(proc) == []
        aides.close(proc)
        with pytest.raises(OSError):
            urllib.request.urlopen(f"http://127.0.0.1:{server_port}/", timeout=2)
        with pymupdf.open(pdf) as doc:
            assert [p.rotation for p in doc] == [90, 0, 0]
    finally:
        if proc.poll() is None:
            aides.kill(proc)
    aides.no_exe_left(run_dir)


@pytest.mark.xfail(strict=False, raises=BlockedByWindows, reason="B04 : Windows peut bloquer l'exécutable non signé sur ce PC (verdict instable) ; livraison par le lanceur pythonw, décision de l'humain du 2026-11-14")
def test_executable_without_argument_opens_an_empty_window_and_no_debugging_port(run_dir, browser):  # noqa: F811
    # Without a file: the window is empty (seen through the port given by the variable).
    cdp_port = aides.free_port()
    proc = aides.launch(run_dir, cdp_port=cdp_port)
    try:
        with aides.window(proc, browser.browser_type, cdp_port) as page:
            expect(page.locator("#empty-state")).to_be_visible()
            expect(page.locator("#doc-name")).to_have_text("")
            assert page.evaluate("Editor.state.doc") is None
        aides.close(proc)
    finally:
        if proc.poll() is None:
            aides.kill(proc)

    # Without the variable either: only the server listens, on 127.0.0.1.
    proc = aides.launch(run_dir)
    try:
        deadline = time.monotonic() + 90
        while time.monotonic() < deadline:
            assert proc.poll() is None, f"EditeurPDF.exe stopped (code {proc.returncode})"
            family = aides.family(proc)
            titles = [t for _h, t in aides.windows_of({p.pid for p in family})]
            webviews = [p for p in family if p.name().lower() == "msedgewebview2.exe"]
            if WINDOW_TITLE in titles and len(webviews) >= 2 and aides.listening(proc):
                break
            time.sleep(0.5)
        assert WINDOW_TITLE in titles, f"no window titled {WINDOW_TITLE}: {titles}"
        time.sleep(3)  # the WebView2 processes are up: give them time to open a port if they would
        listening = aides.listening(proc)
        # no debugging port: every port is a server of the executable itself on 127.0.0.1 (the
        # engine of the window, and the spare engine of the next tab of step 34), none of WebView2
        assert 1 <= len(listening) <= 2, listening
        assert all(ip == "127.0.0.1" and name == aides.build.EXE for ip, _port, name in listening), listening
        for _ip, port, _name in listening:
            request = urllib.request.Request(f"http://127.0.0.1:{port}/")
            with urllib.request.urlopen(request, timeout=5) as r:
                assert f"<title>{TITLE}</title>" in r.read().decode("utf-8")
        assert aides.outgoing(proc) == []
        aides.close(proc)
    finally:
        if proc.poll() is None:
            aides.kill(proc)
    aides.no_exe_left(run_dir)

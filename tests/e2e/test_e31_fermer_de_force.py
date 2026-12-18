"""Step 31, points 7, 8, 11 and 13 in the real window: « Fermer de force » and « Relancer ».

Skipped unless EDITOR_TEST_REAL_WINDOW=1: it opens a real window on the desktop. The window
starts as tests/fixtures/e08_fenetre.py starts it (``python -P -m app <pdf>``, CDP on the
WebView2 debugging port, a temporary current folder), plus the routes of the tests of step 31
(``ROUTES`` of tests/test_e31_moteur.py) named by ``EDITOR_TEST_ROUTES``, their folder in
``PYTHONPATH``: the child of the window serves them, never the frozen executable.

The document is blocked as a long computation blocks it (``/api/e31/hold`` holds its lock),
then the user's call (``Editor.refresh``) waits: after 5 s the banner shows, « Fermer de
force » kills the child, a new one starts, and the page comes back on the empty screen with
« Le document a été fermé de force. » in less than 5 s; a PDF then opens. Before step 31 the
window had no banner: this test fails there. At the end the window is closed by WM_CLOSE and
no process of its family may remain (point 11).
"""

from __future__ import annotations

import contextlib
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit

import pymupdf
import pytest
from playwright.sync_api import expect

from fixtures.e08_fenetre import (COPY, WAIT, _wait_target, back_to_saved, close_windows_of,
                                  editor_page, family, free_port)
from test_e31_moteur import routes_package

pytestmark = pytest.mark.skipif(os.environ.get("EDITOR_TEST_REAL_WINDOW") != "1",
                                reason="set EDITOR_TEST_REAL_WINDOW=1 to drive the real window")

BANNER = "#stuck-banner"
SEND = """([path, body]) => {
  const token = new URLSearchParams(location.hash.slice(1)).get('token');
  fetch(path, {method: 'POST', headers: {'X-Editor-Token': token, 'Content-Type': 'application/json'},
               body: JSON.stringify(body)}).catch(() => {});
}"""


def release(frame) -> None:
    """Let the engine of ``frame`` go, by a connection of its own. Sent by the page, the release
    waits behind its six connections to the engine, all taken when enough reads of the page wait
    for the lock held: the engine then stays held to the end (proof of step 76)."""
    url = urlsplit(frame.url)
    token = url.fragment.partition("token=")[2].partition("&")[0]
    request = urllib.request.Request(
        f"http://{url.netloc}/api/e31/release", data=b"{}", method="POST",
        headers={"X-Editor-Token": token, "Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=10) as reply:
        assert reply.status == 200


def pdf_file(path: Path, pages: int = 2) -> Path:
    doc = pymupdf.open()
    for i in range(pages):
        doc.new_page().insert_text((72, 72), f"page {i + 1}")
    doc.save(path)
    return path


def engines(members) -> list:
    """The processes of the child of the window (``--serve 0 --child``) among ``members``."""
    found = []
    for member in members:
        with contextlib.suppress(Exception):
            if "--child" in member.cmdline():
                found.append(member)
    return found


@contextlib.contextmanager
def e31_window(pdf: Path, tmp_path: Path, browser_type):
    """The real window on ``pdf`` with the routes of the tests of step 31; yields
    (process, page, state). ``state["killed"] = True`` tells that the test killed the window
    itself: it is then not closed by WM_CLOSE. No process may remain at the end."""
    import psutil

    port = free_port()
    run_dir = tmp_path / "cwd"
    run_dir.mkdir(exist_ok=True)
    routes = tmp_path / "routes"
    name = routes_package(routes)
    env = dict(os.environ, EDITOR_CDP_PORT=str(port), EDITOR_CDP_USER_DATA=str(tmp_path / "wv2"),
               PYTHONPATH=os.pathsep.join([str(routes), str(COPY)]), EDITOR_TEST_ROUTES=name)
    proc = subprocess.Popen([sys.executable, "-P", "-m", "app", str(pdf)], cwd=run_dir, env=env,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    seen: dict[int, psutil.Process] = {}
    state = {"killed": False, "seen": seen}

    def record():
        for member in family(proc.pid):
            seen[member.pid] = member

    try:
        _wait_target(proc, port)
        browser = browser_type.connect_over_cdp(f"http://127.0.0.1:{port}", timeout=20000)
        try:
            page = editor_page(browser)
            page.set_default_timeout(15000)
            page.wait_for_function("window.Editor && Editor.ready && Editor.state.doc",
                                   timeout=WAIT * 1000)
            page.evaluate("Editor.ready")
            record()
            yield proc, page, state
        finally:
            record()
            if not state["killed"]:
                with contextlib.suppress(Exception):
                    back_to_saved(page)
            with contextlib.suppress(Exception):
                browser.close()
        record()
        if not state["killed"]:
            assert close_windows_of(set(seen)) >= 1, "no window of the application to close"
            assert proc.wait(timeout=30) == 0
    finally:
        record()
        if proc.poll() is None and not state["killed"]:
            for member in seen.values():
                with contextlib.suppress(psutil.NoSuchProcess):
                    member.terminate()
        _gone, alive = psutil.wait_procs(list(seen.values()), timeout=20)
        for member in alive:
            with contextlib.suppress(psutil.NoSuchProcess):
                member.kill()
        assert not alive, f"processes of the application left after the test: {[m.pid for m in alive]}"


def _engines_now(proc) -> list:
    return engines(family(proc.pid))


def _expect_empty_screen_said(page, start: float) -> None:
    expect(page.get_by_role("button", name="Ouvrir un PDF")).to_be_visible(timeout=5000)
    expect(page.locator("#messages .message.warning").last).to_have_text(
        "Le document a été fermé de force.", timeout=5000)
    took = time.monotonic() - start
    assert took < 5, f"the document was closed by force in {took:.1f} s, not under 5 s"
    assert page.evaluate("Editor.state.doc") is None
    assert "forced" not in page.evaluate("location.hash")
    expect(page.locator(BANNER)).to_be_hidden()


def _open_after(page, other: Path, pages: int) -> None:
    page.evaluate("(p) => Editor._openPath(p)", str(other))
    expect(page.locator("#doc-name")).to_have_text(other.name, timeout=20000)
    expect(page.locator(".thumb")).to_have_count(pages, timeout=20000)


def test_force_close_kills_the_blocked_engine_and_brings_back_the_empty_screen(browser, tmp_path):
    import psutil

    pdf = pdf_file(tmp_path / "bloque.pdf")
    other = pdf_file(tmp_path / "autre.pdf", pages=3)
    with e31_window(pdf, tmp_path, browser.browser_type) as (proc, page, _state):
        expect(page.locator("#doc-name")).to_have_text("bloque.pdf")
        page.evaluate("Editor.api('/api/pages/rotate', {json: {pages: [0], delta: 90}})"
                      ".then(() => Editor.refresh())")
        expect(page.locator("#doc-modified")).to_be_visible()
        old = _engines_now(proc)
        assert old, "the window has no child --serve --child"

        page.evaluate(SEND, ["/api/e31/hold", {"seconds": 120}])
        page.wait_for_timeout(300)
        page.evaluate("void Editor.refresh()")
        banner = page.locator(BANNER)
        expect(banner).to_be_visible(timeout=10000)
        expect(banner.locator("#stuck-late")).to_contain_text("Le document ne répond plus depuis")
        expect(banner.get_by_text("Les modifications non enregistrées seront perdues.", exact=True)).to_be_visible()
        expect(banner.get_by_role("button", name="Attendre", exact=True)).to_be_visible()
        force = banner.get_by_role("button", name="Fermer de force", exact=True)
        expect(force).to_be_visible()

        start = time.monotonic()
        force.click()
        _expect_empty_screen_said(page, start)
        _gone, alive = psutil.wait_procs(old, timeout=5)
        assert alive == [], f"the blocked child is still alive: {[m.pid for m in alive]}"
        new = _engines_now(proc)
        assert new and not {m.pid for m in new} & {m.pid for m in old}

        _open_after(page, other, 3)


def test_an_engine_dead_by_itself_is_started_again_by_relancer(browser, tmp_path):
    import psutil

    pdf = pdf_file(tmp_path / "plante.pdf")
    other = pdf_file(tmp_path / "suivant.pdf", pages=2)
    with e31_window(pdf, tmp_path, browser.browser_type) as (proc, page, _state):
        old = _engines_now(proc)
        assert old
        page.evaluate(SEND, ["/api/e31/die", {}])
        _gone, alive = psutil.wait_procs(old, timeout=10)
        assert alive == [], "the child did not end"
        page.evaluate("Editor.refresh().catch(() => {})")
        banner = page.locator(BANNER)
        expect(banner).to_be_visible(timeout=5000)
        expect(banner.locator("#stuck-stopped")).to_be_visible()
        expect(banner.get_by_role("button", name="Attendre", exact=True)).to_be_hidden()
        expect(banner.get_by_role("button", name="Fermer de force", exact=True)).to_be_hidden()
        start = time.monotonic()
        banner.get_by_role("button", name="Relancer", exact=True).click()
        _expect_empty_screen_said(page, start)
        assert _engines_now(proc)
        _open_after(page, other, 2)


def test_the_cross_closes_a_blocked_document_and_leaves_no_process(browser, tmp_path):
    """Points 10 and 11: the cross asks the child within 0.5 s (a busy child counts as modified),
    the page asks its question, « Ne pas enregistrer » closes the window; the child, still held
    by its computation, gets its 10 s, then is killed: the window process ends with code 0 and
    no process of its family is left (checked by e31_window)."""
    pdf = pdf_file(tmp_path / "croix.pdf")
    with e31_window(pdf, tmp_path, browser.browser_type) as (proc, page, state):
        page.evaluate(SEND, ["/api/e31/hold", {"seconds": 120}])
        page.wait_for_timeout(500)
        assert close_windows_of(set(state["seen"])) >= 1
        dialog = page.locator("#close-dialog")
        expect(dialog).to_be_visible(timeout=5000)
        state["killed"] = True  # closed here, not by e31_window
        start = time.monotonic()
        dialog.get_by_role("button", name="Ne pas enregistrer", exact=True).click()
        assert proc.wait(timeout=30) == 0
        took = time.monotonic() - start
        assert took < 15, f"the window took {took:.1f} s to end"

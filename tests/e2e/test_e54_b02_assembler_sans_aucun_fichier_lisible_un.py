"""Step 54, point 3 and the guide (docs/e54_guide.md): « Assembler » with no file readable, while a
document is open in the window, leaves a new tab with a blank page.

Defect: ``assemble`` of app/static/assembler.js clicks « Nouvelle page vierge » (#btn-new) to get a
tab before it asks the engine anything; when no file can be assembled (protected, not a PDF), the
error is said in that new tab, and the tab stays, holding « Sans titre.pdf », a blank page the
human never asked for. The guide says « Si aucun fichier ne peut l'être, rien ne s'ouvre et le
message les nomme tous. »

Expected: the message names the files, and the window keeps only the tab it had (no new tab, or the
new tab closed again).

The tabs are driven without a real window, as tests/e2e/test_e37_b10_sur_mac_cmd_p_dans_un.py does:
the page of the window is served by a child of the engine (app.window._Engine), its native API is
the contract of app/window.py answered by Python, every tab a child of its own (_Tabs.open).
"""

from __future__ import annotations

import time

import pytest

import app.window as appwin
from fixtures import e54_pdfs

WINDOW = """
if (window.top === window) {
  const known = {
    open_tab: () => window.e54_open_tab(),
    close_tab: (t) => window.e54_close_tab(t || null),
    pick_files: () => Promise.resolve(null),
    pick_save_path: () => Promise.resolve(null),
    real_path: (p) => window.e54_real(p),
    close_window: () => Promise.resolve(true),
    restart_engine: () => Promise.reject(new Error('not in this test')),
  };
  const api = new Proxy(known, { get(target, name) {
    if (typeof name !== 'string') return target[name];
    return (...args) => (name in target ? target[name](...args) : Promise.resolve(null));
  } });
  window.pywebview = { api };
}
"""

NOTHING = "Aucun fichier n'a pu être assemblé"


class Precondition(Exception):
    """A precondition of the test failed, apart from the assertion of the defect."""


@pytest.fixture
def window_page(browser, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    first = appwin._Engine()
    first.launch()
    pool = appwin._Tabs(first)
    context = None
    try:
        first.wait_ready()
        pool.learn(first)
        context = browser.new_context(viewport={"width": 1280, "height": 900}, reduced_motion="reduce")
        context.add_init_script(WINDOW)
        context.expose_function("e54_open_tab", lambda: pool.open())
        context.expose_function("e54_close_tab", lambda t: pool.close(t))
        context.expose_function("e54_real", lambda p: appwin.real_path(p))
        page = context.new_page()
        page.set_default_timeout(20000)
        page.goto(first.address())
        page.wait_for_function("window.Editor && Editor.ready && Editor.tabs")
        yield page
    finally:
        if context is not None:
            context.close()
        pool.stop()


def _wait_tabs(page, count):
    deadline = time.monotonic() + 40
    while time.monotonic() < deadline:
        tabs = page.evaluate("Editor.tabs.list()")
        if len(tabs) == count and all(t["open"] for t in tabs):
            return tabs
        page.wait_for_timeout(150)
    raise Precondition(page.evaluate("Editor.tabs.list()"))


def _said(page):
    for frame in page.frames:
        try:
            texts = frame.evaluate("[...document.querySelectorAll('.message.error')].map(m => m.textContent.trim())")
        except Exception:  # noqa: BLE001 - a frame still loading
            continue
        for text in texts:
            if text.startswith(NOTHING):
                return text
    return None


def test_nothing_assembled_leaves_no_new_tab(window_page, tmp_path):
    page = window_page
    made = e54_pdfs.write_set(tmp_path / "choix", {
        "courant.pdf": e54_pdfs.labelled("courant"),
        "protege.pdf": e54_pdfs.protected(),
        "notes.pdf": e54_pdfs.not_a_pdf(),
    })
    page.evaluate("(p) => Editor.tabs.openPath(p)", str(made["courant.pdf"]))
    before = _wait_tabs(page, 1)
    # precondition: the window holds one tab, its document open
    if not (len(before) == 1 and before[0]["path"] and before[0]["path"].endswith("courant.pdf")):
        raise Precondition(before)

    page.evaluate("(p) => { Editor.e54.assemble(p); }", [str(made["protege.pdf"]), str(made["notes.pdf"])])
    deadline = time.monotonic() + 60
    said = None
    while time.monotonic() < deadline and said is None:
        said = _said(page)
        page.wait_for_timeout(200)
    if said is None or "protege.pdf" not in said or "notes.pdf" not in said:
        raise Precondition("no message named the files left out: %r" % said)
    page.wait_for_timeout(1500)
    tabs = page.evaluate("Editor.tabs.list()")
    assert len(tabs) == 1, f"a new tab stays after nothing was assembled: {tabs}"

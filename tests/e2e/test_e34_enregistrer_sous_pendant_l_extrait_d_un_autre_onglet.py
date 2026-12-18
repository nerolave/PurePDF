"""Step 34, defect: « Enregistrer sous » onto the file another tab is extracting to is let through.

The claims of app/static/onglets.js (`claims`, `holderOf`) count the file a tab holds, the file
it opens and the file a save of it writes, the last one told by `Editor.watchCalls` on
``/api/document/save`` only. « Sauvegarder dans un nouveau PDF » (« Extraire » of app/static/
pages.js, ``/api/pages/extract``) also writes a PDF chosen by the dialog, and is not claimed:
while its engine is busy (a long computation, a big PDF, the NAS of convention 3), « Enregistrer
sous » of another tab onto the same name is let through and says « enregistré »; the extract
ends after it and replaces the file. The tab that saved shows the file saved (no « modifié »:
closing it asks nothing) while its document is on no disk any more.

The busy engine is the one of step 31 (``/api/e31/hold`` holds the lock of the document of the
frame, ``/api/e31/release`` lets it go). The extract is started as ``saveToNewPdf`` of pages.js
does it (Editor.pickSavePath, then Editor.api with ``overwrite: Editor.native``), not by its
button. Expected (recette 34, point 6: nothing is lost without being asked; the claims of the fix
of B24 and B25: no tab writes a file another tab writes): the « Enregistrer sous » is refused, or
the extract is, so that a tab that says its file saved has its document in that file. Skipped
unless EDITOR_TEST_REAL_WINDOW=1.
"""

from __future__ import annotations

import os
import time

import pymupdf
import pytest

from test_e31_fermer_de_force import SEND, e31_window, release
from test_e34_onglets import ROTATE, _open, _pdf

pytestmark = pytest.mark.skipif(os.environ.get("EDITOR_TEST_REAL_WINDOW") != "1",
                                reason="set EDITOR_TEST_REAL_WINDOW=1 to drive the real window")

DIALOG = """(saved) => {
  const api = window.pywebview.api;
  window.e34Asked = [];
  api.e34_pick_save_path = async (suggested) => { window.e34Asked.push(['save', suggested]); return saved; };
  api.pick_files = async () => null;
}"""

# « Sauvegarder dans un nouveau PDF » of page 1, as saveToNewPdf of app/static/pages.js calls it
EXTRACT = """() => {
  window.e34Extract = 'pending';
  (async () => {
    const path = await Editor.pickSavePath({ suggested: 'beta_extrait.pdf', title: 'Sauvegarder dans un nouveau PDF' });
    if (!path) return 'no path';
    await Editor.api('/api/pages/extract', { json: { pages: [0], path, overwrite: Editor.native } });
    return 'written';
  })().then((r) => { window.e34Extract = r; }, (e) => { window.e34Extract = 'refused ' + (e && e.code); });
}"""


class Precondition(Exception):
    pass


def _content(path) -> str:
    with pymupdf.open(path) as doc:
        return f"{doc.page_count} pages, page 1 turned {doc[0].rotation}"


def test_save_as_onto_the_file_another_tab_is_extracting_to_is_refused(browser, tmp_path):
    a = _pdf(tmp_path / "alpha.pdf", 3, "alpha")
    b = _pdf(tmp_path / "beta.pdf", 2, "beta")
    target = tmp_path / "nouveau.pdf"
    with e31_window(a, tmp_path, browser.browser_type) as (proc, page, state):
        try:
            _tabs_b, frame = _open(page, b, 2)
            page.evaluate(DIALOG, str(target))
            # the engine of beta.pdf is busy (a long computation): its extract waits for it
            frame.evaluate(SEND, ["/api/e31/hold", {"seconds": 60}])
            page.wait_for_timeout(500)
            frame.evaluate(EXTRACT)
            deadline = time.monotonic() + 15
            while not page.evaluate("window.e34Asked.length >= 1"):
                if time.monotonic() > deadline:
                    raise Precondition("the extract of beta.pdf asked for no file")
                page.wait_for_timeout(100)
            page.wait_for_timeout(1000)
            if frame.evaluate("window.e34Extract") != "pending" or target.exists():
                raise Precondition(f"the extract is not in progress: {frame.evaluate('window.e34Extract')}")
            # meanwhile, alpha.pdf (the first tab) changed, then « Enregistrer sous » onto the same name
            page.evaluate("Editor.tabs.activate(0)")
            page.wait_for_timeout(300)
            page.evaluate(ROTATE)
            page.wait_for_function("Editor.state.doc && Editor.state.doc.modified")
            page.locator("#viewer").click(position={"x": 5, "y": 5})
            page.keyboard.press("Control+Shift+s")
            page.wait_for_function("window.e34Asked.length >= 2")
            page.wait_for_timeout(3000)
            host_says_saved = page.evaluate("!!Editor.state.doc && Editor.state.doc.path === %r "
                                            "&& !Editor.state.doc.modified" % str(target))
            on_disk_then = _content(target) if target.exists() else "no file"
            # the engine of beta.pdf answers again: its extract goes on
            release(frame)
            deadline = time.monotonic() + 30
            while frame.evaluate("window.e34Extract") == "pending":
                if time.monotonic() > deadline:
                    raise Precondition("the extract of beta.pdf never ended")
                page.wait_for_timeout(200)
            page.wait_for_timeout(1000)
            extract = frame.evaluate("window.e34Extract")
            on_disk = _content(target) if target.exists() else "no file"
            host_now = page.evaluate("Editor.state.doc && [Editor.state.doc.path, Editor.state.doc.modified]")
            assert not host_says_saved or on_disk == "3 pages, page 1 turned 90", (
                f"« Enregistrer sous » of alpha.pdf onto {target.name}, which the extract of beta.pdf "
                f"was writing, was let through: the first tab says it saved (on disk then: {on_disk_then}); "
                f"the extract ({extract}) then replaced it: the file has {on_disk}, the first tab still "
                f"shows {host_now} (not « modifié »), and its turned page is on no disk "
                f"(alpha.pdf: {_content(a)})")
        finally:
            state["killed"] = True
            proc.kill()

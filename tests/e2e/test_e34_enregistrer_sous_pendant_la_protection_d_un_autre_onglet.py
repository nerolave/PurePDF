"""Step 34, defect: « Enregistrer sous » onto the file another tab writes by « Protection » is let through.

The claims of app/static/onglets.js (`claims`, `holderOf`) count the file a save of a tab writes
as told by `Editor.watchCalls` on ``/api/document/save`` only. « Protection » (app/static/
protection.js, ``/api/structure/write``) writes the document to a file chosen by the dialog and
then opens that file in its tab, as « Enregistrer sous » does, and is not claimed: while its
engine is busy (a long computation, a big PDF, the NAS of convention 3), « Enregistrer sous » of
another tab onto the same name is let through and says « enregistré »; the write of
« Protection » ends after it and replaces the file: the tab that saved first shows it saved (no
« modifié »: closing it asks nothing) while its document is on no disk any more. (The tab of
« Protection » then opens that file too, two tabs on one file as in B18; this test calls the
route without the refresh of protection.js, so it counts that second tab only if it shows.)

The busy engine is the one of step 31 (``/api/e31/hold`` holds the lock of the document of the
frame, ``/api/e31/release`` lets it go). « Protection » is started as `write` of protection.js
calls it (Editor.pickSavePath, then Editor.api with ``overwrite: Editor.native`` and the revision
of the document), with no password and no watermark, not by its button. Expected (recette 34,
point 2: a PDF is open in one tab only; point 6: nothing is lost without being asked; the claims
of the fix of B24 and B25): the « Enregistrer sous » is refused, or the write of « Protection »
is, so that a tab that says its file saved has its document in that file, and at most one tab
holds it. Skipped unless EDITOR_TEST_REAL_WINDOW=1.
"""

from __future__ import annotations

import os
import time

import pymupdf
import pytest

from test_e31_fermer_de_force import SEND, e31_window, release
from test_e34_onglets import ROTATE, _open, _pdf, _tabs

pytestmark = pytest.mark.skipif(os.environ.get("EDITOR_TEST_REAL_WINDOW") != "1",
                                reason="set EDITOR_TEST_REAL_WINDOW=1 to drive the real window")

DIALOG = """(saved) => {
  const api = window.pywebview.api;
  window.e34Asked = [];
  api.e34_pick_save_path = async (suggested) => { window.e34Asked.push(['save', suggested]); return saved; };
  api.pick_files = async () => null;
}"""

# « Protection » with no password and no watermark, as write of app/static/protection.js calls it
PROTECT = """() => {
  window.e34Protect = 'pending';
  (async () => {
    const path = await Editor.pickSavePath({ suggested: Editor.state.doc.path });
    if (!path) return 'no path';
    await Editor.api('/api/structure/write', { json: { opening: { mode: 'none' },
      permissions: { print: true, copy: true, modify: true, annotate: true }, owner: null, watermark: null, path, overwrite: Editor.native, revision: Editor.state.doc.revision } });
    return 'written';
  })().then((r) => { window.e34Protect = r; }, (e) => { window.e34Protect = 'refused ' + (e && e.code); });
}"""


class Precondition(Exception):
    pass


def _content(path) -> str:
    with pymupdf.open(path) as doc:
        return f"{doc.page_count} pages, page 1 turned {doc[0].rotation}"


def _on(tabs, path) -> list[dict]:
    found = []
    for t in tabs:
        try:
            if t["open"] and t["path"] and os.path.exists(t["path"]) and os.path.samefile(t["path"], path):
                found.append(t)
        except OSError:
            pass
    return found


def test_save_as_onto_the_file_another_tab_protects_to_is_refused(browser, tmp_path):
    a = _pdf(tmp_path / "alpha.pdf", 3, "alpha")
    b = _pdf(tmp_path / "beta.pdf", 2, "beta")
    target = tmp_path / "nouveau.pdf"
    with e31_window(a, tmp_path, browser.browser_type) as (proc, page, state):
        try:
            _tabs_b, frame = _open(page, b, 2)
            page.evaluate(DIALOG, str(target))
            # the engine of beta.pdf is busy (a long computation): its « Protection » waits for it
            frame.evaluate(SEND, ["/api/e31/hold", {"seconds": 60}])
            page.wait_for_timeout(500)
            frame.evaluate(PROTECT)
            deadline = time.monotonic() + 15
            while not page.evaluate("window.e34Asked.length >= 1"):
                if time.monotonic() > deadline:
                    raise Precondition("the « Protection » of beta.pdf asked for no file")
                page.wait_for_timeout(100)
            page.wait_for_timeout(1000)
            if frame.evaluate("window.e34Protect") != "pending" or target.exists():
                raise Precondition(f"the « Protection » is not in progress: {frame.evaluate('window.e34Protect')}")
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
            # the engine of beta.pdf answers again: its « Protection » goes on
            release(frame)
            deadline = time.monotonic() + 30
            while frame.evaluate("window.e34Protect") == "pending":
                if time.monotonic() > deadline:
                    raise Precondition("the « Protection » of beta.pdf never ended")
                page.wait_for_timeout(200)
            page.wait_for_timeout(1000)
            written = frame.evaluate("window.e34Protect")
            if written == "refused structure_bad_request":
                raise Precondition("the body of the « Protection » is refused by the engine")
            on_disk = _content(target) if target.exists() else "no file"
            host_now = page.evaluate("Editor.state.doc && [Editor.state.doc.path, Editor.state.doc.modified]")
            frame_path = frame.evaluate("Editor.state.doc && Editor.state.doc.path")
            on_target = _on(_tabs(page), target)
            assert not host_says_saved or (on_disk == "3 pages, page 1 turned 90" and len(on_target) <= 1), (
                f"« Enregistrer sous » of alpha.pdf onto {target.name}, which the « Protection » of beta.pdf "
                f"was writing, was let through: the first tab says it saved (on disk then: {on_disk_then}); "
                f"the « Protection » ({written}) then replaced it: the file has {on_disk}, the frame holds "
                f"{frame_path}, the first tab still shows {host_now} (not « modifié »), its turned page is on "
                f"no disk (alpha.pdf: {_content(a)}), and {len(on_target)} tabs hold one file: "
                f"{[(t['kind'], t['name'], t['modified']) for t in on_target]}")
        finally:
            state["killed"] = True
            proc.kill()

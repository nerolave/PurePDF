"""Step 34, defect: one opening that does not end blocks every later opening of the window.

The fix of B21 puts all the openings of app/static/onglets.js in one chain (`openings` of
openPath: « one opening at a time »). An opening in the first tab when it has no document waits
there for Editor._openPath, that is for the engine of that tab. When that document does not
answer (a long computation, a PDF that MuPDF reads for minutes, the case of the banner « Attendre »
or « Fermer de force » of step 31), every PDF asked meanwhile (« Ouvrir », a drop, a PDF opened
from the Explorer, which the window gives to Editor.tabs.openPath) waits behind it: no tab comes,
nothing is said. Before the fix, the second PDF opened at once in a new tab with its own child.

Recette 34, point 2 (a PDF opened from the Explorer opens in a new tab) and point 8 (a document
that no longer answers shows its banner in its own tab only; the rest stays usable).

The block is the one of step 31 (``/api/e31/hold`` holds the lock of the document of the first
tab). Expected: gamma.pdf, asked while beta.pdf waits for its engine, opens in a new tab of its
own within 10 s. Skipped unless EDITOR_TEST_REAL_WINDOW=1.
"""

from __future__ import annotations

import os
import time

import pytest

from test_e31_fermer_de_force import SEND, e31_window
from test_e34_onglets import _pdf, _tabs

pytestmark = pytest.mark.skipif(os.environ.get("EDITOR_TEST_REAL_WINDOW") != "1",
                                reason="set EDITOR_TEST_REAL_WINDOW=1 to drive the real window")


class Precondition(Exception):
    pass


def test_a_pdf_asked_while_another_opening_waits_opens_in_its_own_tab(browser, tmp_path):
    a = _pdf(tmp_path / "alpha.pdf", 2, "alpha")
    b = _pdf(tmp_path / "beta.pdf", 2, "beta")
    c = _pdf(tmp_path / "gamma.pdf", 2, "gamma")
    with e31_window(a, tmp_path, browser.browser_type) as (proc, page, state):
        try:
            # the first tab, alone, closes its document: the window stays on the screen of the launch
            page.evaluate("Editor.closeDocument()")
            page.wait_for_function("!Editor.state.doc", timeout=10000)
            if len(_tabs(page)) != 1:
                raise Precondition(f"the first tab is not alone: {_tabs(page)}")
            # its engine stops answering (step 31), then beta.pdf is asked there
            page.evaluate(SEND, ["/api/e31/hold", {"seconds": 40}])
            page.wait_for_timeout(500)
            page.evaluate("(p) => { Editor.tabs.openPath(p); }", str(b))
            page.wait_for_timeout(1500)
            if page.evaluate("!!Editor.state.doc"):
                raise Precondition("beta.pdf opened although the engine of the first tab is held")
            # a second PDF, as the window gives one from the Explorer
            start = time.monotonic()
            page.evaluate("(p) => { Editor.tabs.openPath(p); }", str(c))
            opened = None
            while time.monotonic() - start < 10:
                tabs = _tabs(page)
                opened = next((t for t in tabs if t["open"] and t["name"] == "gamma.pdf"), None)
                if opened:
                    break
                page.wait_for_timeout(200)
            took = time.monotonic() - start
            tabs = _tabs(page)
            assert opened is not None, (
                f"gamma.pdf, asked while beta.pdf waits for the engine of the first tab, has no tab "
                f"after {took:.1f} s: {[(t['kind'], t['name'], t['open']) for t in tabs]}")
        finally:
            state["killed"] = True
            proc.kill()

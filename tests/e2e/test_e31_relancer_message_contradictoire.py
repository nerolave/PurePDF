"""Step 31, point 8 in the real window: the message beside « Relancer » tells another gesture.

Defect: when the engine of the window dies by itself, the first call that fails shows the banner
with « Relancer » (point 8), and at the same moment the panel « Messages » writes in red
« PurePDF ne répond plus. Fermez-le puis relancez-le. » (MESSAGES.network of core.js, the
message of a refused call before step 31). The user reads two instructions at once: the banner
offers to start the engine again in one click, the message says to close the whole editor and
start it again by hand.

Expected: in the window (native API present), the message of a refused call does not tell to
close the editor while the banner offers « Relancer »: no message saying « Fermez-le », or a
message that sends to « Relancer ». In a browser (no native API) the advice to start the editor
again stays right, and is not checked here.

Skipped unless EDITOR_TEST_REAL_WINDOW=1 (it opens a real window).
"""

from __future__ import annotations

import os

import pytest
from playwright.sync_api import expect

from test_e31_fermer_de_force import SEND, _engines_now, e31_window, pdf_file

pytestmark = pytest.mark.skipif(os.environ.get("EDITOR_TEST_REAL_WINDOW") != "1",
                                reason="set EDITOR_TEST_REAL_WINDOW=1 to drive the real window")


class PreconditionError(Exception):
    """The setting of the test is not the one expected (not the defect)."""


def test_the_message_of_a_dead_engine_does_not_tell_to_close_the_editor_beside_relancer(browser, tmp_path):
    import psutil

    pdf = pdf_file(tmp_path / "plante.pdf")
    with e31_window(pdf, tmp_path, browser.browser_type) as (proc, page, _state):
        old = _engines_now(proc)
        if not old:
            raise PreconditionError("the window has no child --serve --child")
        if not page.evaluate("!!(window.pywebview && window.pywebview.api && window.pywebview.api.restart_engine)"):
            raise PreconditionError("the page of the window has no native restart_engine")
        page.evaluate(SEND, ["/api/e31/die", {}])
        _gone, alive = psutil.wait_procs(old, timeout=10)
        if alive:
            raise PreconditionError("the child did not end")
        page.evaluate("Editor.refresh().catch(() => {})")
        banner = page.locator("#stuck-banner")
        expect(banner).to_be_visible(timeout=5000)
        relancer = banner.get_by_role("button", name="Relancer", exact=True)
        if not relancer.is_visible():
            raise PreconditionError("the banner of a dead engine shows no « Relancer »")
        page.wait_for_timeout(500)
        said = page.evaluate("[...document.querySelectorAll('#messages .message')].map((m) => m.textContent)")
        contrary = [m for m in said if "Fermez-le" in m]
        assert not contrary, (
            "beside the banner offering « Relancer », the messages tell to close the editor: %r" % contrary)
        relancer.click()
        expect(page.get_by_role("button", name="Ouvrir un PDF")).to_be_visible(timeout=10000)

"""Step 34, defect: while the window asks its closing questions, a tab already asked can be changed
again from the bar, and the window then closes without asking about it: the change is lost
(recette 34, point 6: « rien ne se perd sans avoir été demandé »).

Two tabs: alpha.pdf (the host, unchanged) and beta.pdf (a frame, a page turned). The window is
closed (WM_CLOSE, as its cross does): alpha.pdf has nothing to save, so it passes at once, and the
question of beta.pdf shows in its tab. The bar stays usable under this question (the question is
modal in the frame only): a click on alpha.pdf, a page of alpha.pdf turned, a click back on
beta.pdf, and « Ne pas enregistrer » for beta.pdf. The window then closes at once: the change of
alpha.pdf, made after its turn of the questions, is lost without a word, its file unchanged on disk.

Expected: alpha.pdf, changed again before the window is closed, is asked about (or the bar does not
let one leave the question), and the window stays open until it is answered.
Skipped unless EDITOR_TEST_REAL_WINDOW=1.
"""

from __future__ import annotations

import os
import time

import pytest
from playwright.sync_api import expect

from fixtures.e08_fenetre import close_windows_of, family
from test_e31_fermer_de_force import e31_window
from test_e34_onglets import ROTATE, _open, _pdf, _tab

pytestmark = pytest.mark.skipif(os.environ.get("EDITOR_TEST_REAL_WINDOW") != "1",
                                reason="set EDITOR_TEST_REAL_WINDOW=1 to drive the real window")

DIALOG_OPEN = "() => { const d = document.getElementById('close-dialog'); return !!(d && d.open); }"


class Precondition(Exception):
    pass


def test_a_tab_changed_after_its_question_is_asked_again(browser, tmp_path):
    a = _pdf(tmp_path / "alpha.pdf", 3, "alpha")
    b = _pdf(tmp_path / "beta.pdf", 3, "beta")
    alpha_bytes = a.read_bytes()
    with e31_window(a, tmp_path, browser.browser_type) as (proc, page, state):
        try:
            _tabs_b, frame = _open(page, b, 2)
            frame.evaluate(ROTATE)
            frame.wait_for_function("Editor.state.doc && Editor.state.doc.modified")
            _tab(page, "alpha.pdf").click()
            expect(_tab(page, "alpha.pdf")).to_have_attribute("aria-selected", "true")
            if page.evaluate("Editor.state.doc.modified"):
                raise Precondition("alpha.pdf is changed before the closing")
            # the cross of the window: alpha.pdf passes (nothing to save), beta.pdf is asked
            pids = {m.pid for m in family(proc.pid)}
            if close_windows_of(pids) < 1:
                raise Precondition("no window to close")
            frame.wait_for_function(DIALOG_OPEN, timeout=15000)
            expect(_tab(page, "beta.pdf")).to_have_attribute("aria-selected", "true")
            # under the question of beta.pdf, back to alpha.pdf from the bar, a page turned there
            _tab(page, "alpha.pdf").click()
            expect(_tab(page, "alpha.pdf")).to_have_attribute("aria-selected", "true")
            page.evaluate(ROTATE)
            page.wait_for_function("Editor.state.doc && Editor.state.doc.modified")
            expect(_tab(page, "alpha.pdf").locator(".e34-dot")).to_be_visible()
            # back to the question of beta.pdf, « Ne pas enregistrer » for beta.pdf
            _tab(page, "beta.pdf").click()
            if not frame.evaluate(DIALOG_OPEN):
                raise Precondition("the question of beta.pdf is no longer shown")
            frame.locator("#close-dialog").get_by_role("button", name="Ne pas enregistrer").click()
            # either alpha.pdf is asked about, or the window closes without a word
            deadline = time.monotonic() + 10
            asked = False
            while time.monotonic() < deadline and proc.poll() is None:
                try:
                    asked = bool(page.evaluate(DIALOG_OPEN))
                except Exception:
                    asked = False
                if asked:
                    break
                try:
                    page.wait_for_timeout(200)
                except Exception:
                    time.sleep(0.2)  # the page is gone with the window
            closed = proc.poll() is not None
            assert asked and not closed, (
                f"the window closed without asking about alpha.pdf (window ended: {closed}, "
                f"question about alpha.pdf: {asked}, alpha.pdf unchanged on disk: "
                f"{a.read_bytes() == alpha_bytes}): its turned page is lost")
        finally:
            state["killed"] = True
            if proc.poll() is None:
                proc.kill()

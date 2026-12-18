"""Step 34, defect (regression of B01 under another form): a tab closed by its own « Fermer le
document » button while the window asks its closing questions leaves the window impossible to
close (recette 34, points 5 and 6; same cause as B01: a question sent to a tab that will never
answer it, so that Editor.tabs.askClose never ends).

Three tabs: alpha.pdf (the host), beta.pdf (a frame, a page turned) and gamma.pdf (a frame,
unchanged). With beta.pdf shown, the window is closed (WM_CLOSE, as its cross does): the question
of beta.pdf shows in its tab, and the bar stays usable. A click on gamma.pdf, then its own button
« Fermer le document » (not its cross, refused since B01): gamma.pdf has nothing to save, its tab
goes. Back on beta.pdf, « Ne pas enregistrer »: alpha.pdf has nothing to ask, and the questions
go on to gamma.pdf, gone, whose answer never comes. The window stays open; its cross (WM_CLOSE
again) does nothing any more (and, read in onglets.js, not tested: askingClose stays true, so the
cross of a tab is refused too): the window can only be killed, which loses without a question what
another tab would hold.

Expected: once beta.pdf is answered, nothing is left to ask and the window closes.
Skipped unless EDITOR_TEST_REAL_WINDOW=1.
"""

from __future__ import annotations

import contextlib
import os
import time

import pytest
from playwright.sync_api import expect

from fixtures.e08_fenetre import close_windows_of, family
from test_e31_fermer_de_force import e31_window
from test_e34_onglets import ROTATE, _frame, _open, _pdf, _tab, _tabs

pytestmark = pytest.mark.skipif(os.environ.get("EDITOR_TEST_REAL_WINDOW") != "1",
                                reason="set EDITOR_TEST_REAL_WINDOW=1 to drive the real window")

DIALOG_OPEN = "() => { const d = document.getElementById('close-dialog'); return !!(d && d.open); }"


class Precondition(Exception):
    pass


def _ended_within(proc, page, seconds: float) -> bool:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            return True
        try:
            page.wait_for_timeout(200)
        except Exception:
            time.sleep(0.2)  # the page is gone with the window
    return proc.poll() is not None


def test_a_tab_closed_by_its_button_under_the_closing_question_lets_the_window_close(browser, tmp_path):
    a = _pdf(tmp_path / "alpha.pdf", 2, "alpha")
    b = _pdf(tmp_path / "beta.pdf", 2, "beta")
    c = _pdf(tmp_path / "gamma.pdf", 2, "gamma")
    with e31_window(a, tmp_path, browser.browser_type) as (proc, page, state):
        try:
            tabs_b, frame_b = _open(page, b, 2)
            tabs_c, frame_c = _open(page, c, 3)
            frame_b = _frame(page, tabs_c[1]["port"])
            frame_b.evaluate(ROTATE)
            frame_b.wait_for_function("Editor.state.doc && Editor.state.doc.modified")
            _tab(page, "beta.pdf").click()
            expect(_tab(page, "beta.pdf")).to_have_attribute("aria-selected", "true")
            if frame_c.evaluate("Editor.state.doc.modified") or page.evaluate("Editor.state.doc.modified"):
                raise Precondition("alpha.pdf or gamma.pdf is changed")
            pids = {m.pid for m in family(proc.pid)}
            if close_windows_of(pids) < 1:
                raise Precondition("no window to close")
            frame_b.wait_for_function(DIALOG_OPEN, timeout=15000)
            # under the question of beta.pdf: gamma.pdf closed by its own button
            _tab(page, "gamma.pdf").click()
            expect(_tab(page, "gamma.pdf")).to_have_attribute("aria-selected", "true")
            with contextlib.suppress(Exception):
                frame_c.locator("#btn-close").click(timeout=3000)
            page.wait_for_timeout(1500)
            names = [t["name"] for t in _tabs(page)]
            # back to beta.pdf, « Ne pas enregistrer »
            _tab(page, "beta.pdf").click()
            if not frame_b.evaluate(DIALOG_OPEN):
                raise Precondition("the question of beta.pdf is no longer shown")
            frame_b.locator("#close-dialog").get_by_role("button", name="Ne pas enregistrer").click()
            ended = _ended_within(proc, page, 10)
            again = None
            if not ended:
                # the cross of the window, once more
                close_windows_of({m.pid for m in family(proc.pid)})
                again = _ended_within(proc, page, 8)
            assert ended or again, (
                f"beta.pdf answered, alpha.pdf unchanged, gamma.pdf closed by its button (tabs then {names}): "
                f"the window stays open, and its cross does nothing any more (asking: "
                f"{page.evaluate('Editor.tabs.list().map(t => t.name)')})")
        finally:
            state["killed"] = True
            if proc.poll() is None:
                proc.kill()

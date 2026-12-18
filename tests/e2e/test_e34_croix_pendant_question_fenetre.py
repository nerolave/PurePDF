"""Step 34, defect: the cross of a tab clicked while the closing of the window asks this tab
its question leaves the window impossible to close (recette 34, points 5 and 6).

The closing of the window asks each tab in turn (``askClose`` of onglets.js, a message
``ask-close`` to the frame, its answer awaited by ``waiting`` under the key of the tab). The
cross of the same tab, clicked while that question is shown, asks the frame ``close-doc`` and
replaces the awaited answer: once the user answers the question of the window (here « Ne pas
enregistrer »), its answer is dropped, the closing never ends and ``askingClose`` stays true, so
every later click on the cross of the window (or Alt+F4) does nothing.

Expected: after « Ne pas enregistrer » for the only modified tab, the window ends; at the least,
a new closing of the window closes it or asks again. Skipped unless EDITOR_TEST_REAL_WINDOW=1.
"""

from __future__ import annotations

import contextlib
import os
import time

import psutil
import pytest
from playwright.sync_api import expect

from fixtures.e08_fenetre import close_windows_of, family
from test_e31_fermer_de_force import e31_window
from test_e34_onglets import ROTATE, _open, _pdf, _tab

pytestmark = pytest.mark.skipif(os.environ.get("EDITOR_TEST_REAL_WINDOW") != "1",
                                reason="set EDITOR_TEST_REAL_WINDOW=1 to drive the real window")


class Precondition(Exception):
    pass


def _ended(proc, seconds: float) -> bool:
    with contextlib.suppress(Exception):
        proc.wait(timeout=seconds)
    return proc.poll() is not None


def _asking(page, frame) -> bool:
    for where in (page, frame):
        with contextlib.suppress(Exception):
            if where.locator("#close-dialog").is_visible():
                return True
    return False


def test_window_still_closes_after_a_tab_cross_during_its_question(browser, tmp_path):
    a = _pdf(tmp_path / "hote.pdf", 2)
    b = _pdf(tmp_path / "modifie.pdf", 2)
    with e31_window(a, tmp_path, browser.browser_type) as (proc, page, state):
        _tabs, frame = _open(page, b, 2)
        frame.evaluate(ROTATE)
        expect(_tab(page, "modifie.pdf").locator(".e34-dot")).to_be_visible()
        members = {m.pid: m for m in family(proc.pid)}
        # precondition: the closing of the window asks its question in the modified tab
        if close_windows_of(set(members)) < 1:
            raise Precondition("no window to close")
        frame_dialog = frame.locator("#close-dialog")
        try:
            frame_dialog.wait_for(state="visible", timeout=10000)
        except Exception as error:
            raise Precondition(f"the closing of the window asked nothing: {error}") from None
        # meanwhile the cross of that tab; its question « Fermer le document » refused
        asked: list[str] = []

        def refuse(dialog):
            asked.append(dialog.message)
            dialog.dismiss()

        page.on("dialog", refuse)
        page.get_by_role("button", name="Fermer l'onglet modifie.pdf").click()
        # the cross asks « Fermer le document » (refused above), or nothing while the window asks
        page.wait_for_timeout(1500)
        if not frame_dialog.is_visible():
            raise Precondition("the question of the window is no longer shown")
        # the answer to the question of the window: « Ne pas enregistrer »
        state["killed"] = True  # closed here (or killed below), not by the helper
        frame_dialog.get_by_role("button", name="Ne pas enregistrer", exact=True).click()
        closed = _ended(proc, 10)
        asked_again = False
        if not closed:
            # a second closing of the window must close it or ask again
            close_windows_of(set(members))
            deadline = time.monotonic() + 10
            while time.monotonic() < deadline and not closed and not asked_again:
                closed = proc.poll() is not None
                asked_again = _asking(page, frame)
                time.sleep(0.2)
        if proc.poll() is None:
            # every process of the window ends here, whatever the verdict
            for member in members.values():
                with contextlib.suppress(psutil.NoSuchProcess):
                    member.kill()
            psutil.wait_procs(list(members.values()), timeout=20)
        assert closed or asked_again, (
            "after « Ne pas enregistrer » the window stays open, and a new closing of the window "
            "neither closes it nor asks anything: the window can no longer be closed")

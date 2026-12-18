"""Step 34, defect (regression of B17, under another form): while the window asks its closing
questions, a text of « Texte » typed in a tab already asked, and not yet validated, is lost when the
window closes: the closing counts a tab again only when its engine revision or its « modifié »
changed, and a case of « Texte » in progress changes neither (recette 34, point 6: « rien ne se
perd sans avoir été demandé »; step 21: a text in progress is asked at the closing of the window).

Two tabs: alpha.pdf (the host, unchanged) and beta.pdf (a frame, a page turned). The window is
closed (WM_CLOSE, as its cross does): alpha.pdf has nothing to save and passes at once, the question
of beta.pdf shows in its tab. Under it, a click on alpha.pdf in the bar, « Ajouter », « Texte », a
click on its page, a text typed in the case (not validated), a click back on beta.pdf and « Ne pas
enregistrer ».

Expected: alpha.pdf is asked about its text in progress (« Appliquer le texte en attente ? ») and
the window stays open until it is answered. Observed: the window closes at once, the text is lost.
Skipped unless EDITOR_TEST_REAL_WINDOW=1.
"""

from __future__ import annotations

import os
import time

import pytest
from playwright.sync_api import expect

from fixtures.e08_fenetre import close_windows_of, family
from test_e21_question_en_attente import real_typed
from test_e31_fermer_de_force import e31_window
from test_e34_onglets import ROTATE, _open, _pdf, _tab

pytestmark = pytest.mark.skipif(os.environ.get("EDITOR_TEST_REAL_WINDOW") != "1",
                                reason="set EDITOR_TEST_REAL_WINDOW=1 to drive the real window")

CLOSE_OPEN = "() => { const d = document.getElementById('close-dialog'); return !!(d && d.open); }"
ASKED = ("() => ['input-dialog', 'close-dialog'].some((id) => { const d = document.getElementById(id);"
         " return !!(d && d.open); })")
TEXT = "Texte jamais perdu sans question"


class Precondition(Exception):
    pass


def test_a_text_in_progress_typed_after_its_turn_is_asked(browser, tmp_path):
    a = _pdf(tmp_path / "alpha.pdf", 3, "alpha")
    b = _pdf(tmp_path / "beta.pdf", 3, "beta")
    with e31_window(a, tmp_path, browser.browser_type) as (proc, page, state):
        try:
            _tabs_b, frame = _open(page, b, 2)
            frame.evaluate(ROTATE)
            frame.wait_for_function("Editor.state.doc && Editor.state.doc.modified")
            _tab(page, "alpha.pdf").click()
            expect(_tab(page, "alpha.pdf")).to_have_attribute("aria-selected", "true")
            if page.evaluate("Editor.state.doc.modified"):
                raise Precondition("alpha.pdf is changed before the closing")
            pids = {m.pid for m in family(proc.pid)}
            if close_windows_of(pids) < 1:
                raise Precondition("no window to close")
            frame.wait_for_function(CLOSE_OPEN, timeout=15000)
            expect(_tab(page, "beta.pdf")).to_have_attribute("aria-selected", "true")
            # under the question of beta.pdf: back to alpha.pdf, a text typed and not validated
            _tab(page, "alpha.pdf").click()
            expect(_tab(page, "alpha.pdf")).to_have_attribute("aria-selected", "true")
            area = real_typed(page, TEXT)
            if area.evaluate("(e) => e.value") != TEXT:
                raise Precondition("the text is not in its case")
            # back to the question of beta.pdf, « Ne pas enregistrer »
            _tab(page, "beta.pdf").click()
            expect(_tab(page, "beta.pdf")).to_have_attribute("aria-selected", "true")
            if not frame.evaluate(CLOSE_OPEN):
                raise Precondition("the question of beta.pdf is no longer shown")
            frame.locator("#close-dialog").get_by_role("button", name="Ne pas enregistrer").click()
            deadline = time.monotonic() + 10
            asked = False
            while time.monotonic() < deadline and proc.poll() is None:
                try:
                    asked = bool(page.evaluate(ASKED))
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
                f"the window closed without asking about the text in progress of alpha.pdf "
                f"(window ended: {closed}, question in alpha.pdf: {asked}): the text is lost")
        finally:
            state["killed"] = True
            if proc.poll() is None:
                proc.kill()

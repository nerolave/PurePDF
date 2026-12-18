"""Step 34, defect: the password question of the first tab takes no key once another PDF opened.

Since the fix of B23 an opening no longer waits for the one before it. The first tab, empty,
opens a protected PDF: its question « Document protégé » (a modal dialog of the page of the host)
waits for the password. A PDF opened meanwhile (from the Explorer, a drop) gets a new tab, which
becomes active. The question stays on the screen, over that tab (a modal dialog is above all the
page, the bar and the frames inert under it), but every key typed into its field is taken by the
keydown handler of app/static/onglets.js (« a frame is shown: its keys go to the frame »),
which cancels it: the password cannot be typed, Entrée and Échap do nothing, the bar cannot be
clicked. Only the mouse on « Annuler » or Ctrl+Tab gets out of it (recette 34, point 2: the PDF
opens in its tab; point 8: the other tabs stay usable).

Expected: the password typed into the question on the screen (or, if a fix hides it under the
other tab, into the question once the first tab is shown again) opens the protected PDF.
Skipped unless EDITOR_TEST_REAL_WINDOW=1.
"""

from __future__ import annotations

import os
import time

import pymupdf
import pytest

from test_e31_fermer_de_force import e31_window
from test_e34_onglets import _pdf, _tabs

pytestmark = pytest.mark.skipif(os.environ.get("EDITOR_TEST_REAL_WINDOW") != "1",
                                reason="set EDITOR_TEST_REAL_WINDOW=1 to drive the real window")

PASSWORD = "secret34"


class Precondition(Exception):
    pass


def _protected(path) -> str:
    doc = pymupdf.open()
    doc.new_page().insert_text((72, 72), "protected 1")
    doc.save(path, encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw=PASSWORD, owner_pw=PASSWORD + "o")
    doc.close()
    return str(path)


def test_the_password_question_takes_its_password_after_another_pdf_opened(browser, tmp_path):
    a = _pdf(tmp_path / "alpha.pdf", 2, "alpha")
    b = _pdf(tmp_path / "beta.pdf", 2, "beta")
    p = _protected(tmp_path / "protege.pdf")
    with e31_window(a, tmp_path, browser.browser_type) as (proc, page, state):
        try:
            page.evaluate("Editor.closeDocument()")
            page.wait_for_function("!Editor.state.doc", timeout=10000)
            if len(_tabs(page)) != 1:
                raise Precondition(f"the first tab is not alone: {_tabs(page)}")
            # the protected PDF in the first tab: its question waits for the password
            page.evaluate("(p) => { Editor.tabs.openPath(p); }", p)
            page.wait_for_function("document.getElementById('password-dialog').open", timeout=10000)
            # beta.pdf meanwhile, as from the Explorer: a tab of its own
            page.evaluate("(p) => { Editor.tabs.openPath(p); }", str(b))
            deadline = time.monotonic() + 20
            while not any(t["open"] and t["name"] == "beta.pdf" for t in _tabs(page)):
                if time.monotonic() > deadline:
                    raise Precondition(f"beta.pdf has no tab of its own: {_tabs(page)}")
                page.wait_for_timeout(200)
            page.wait_for_timeout(500)
            shown = page.evaluate("document.getElementById('password-dialog').open")
            if not shown:
                # a fix that hides the question under the other tab: back to the first tab
                page.evaluate("Editor.tabs.activate(0)")
                page.wait_for_function("document.getElementById('password-dialog').open", timeout=5000)
            field = page.locator("#password-input")
            field.click(timeout=5000)
            page.keyboard.type(PASSWORD)
            typed = field.input_value()
            page.keyboard.press("Enter")
            opened = False
            deadline = time.monotonic() + 10
            while time.monotonic() < deadline:
                if page.evaluate("!!(Editor.state.doc && Editor.state.doc.name === 'protege.pdf')"):
                    opened = True
                    break
                page.wait_for_timeout(200)
            still = page.evaluate("document.getElementById('password-dialog').open")
            assert opened, (
                f"the password typed into the question « Document protégé » (on the screen over the tab "
                f"of beta.pdf: {shown}) did not open protege.pdf within 10 s: the field holds "
                f"{len(typed)} of the {len(PASSWORD)} letters typed; dialog still open: "
                f"{still}; tabs: "
                f"{[(t['kind'], t['name'], t['open'], t['active']) for t in _tabs(page)]}")
        finally:
            state["killed"] = True
            proc.kill()

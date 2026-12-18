"""Step 38, B09: the place of a link stays tied to a tab whose opening failed, and is applied
afterwards to another document.

Editor.tabs.openLink (app/static/onglets.js) keeps the place of the link (its page, its named
destination) on the new tab until that tab's document is open. When the PDF of the link does not
open (an unreadable file named .pdf here; a password cancelled is the same), the tab stays empty
and kept the place: « Nouvelle page vierge » in that tab (Ctrl+N, which the host sends there as
« blank ») then opened a document that received the place of the link, looked for the named
destination of another file, and said so in a false message. Expected: the place of the link is
forgotten with the failed opening; the blank page opens with no word about that destination.

Skipped unless EDITOR_TEST_REAL_WINDOW=1 (the tabs of step 34 live in the real window only).
"""

from __future__ import annotations

import os
import time

import pytest

from fixtures import e38_pdfs
from test_e31_fermer_de_force import e31_window
from test_e34_onglets import _frame, _tabs

pytestmark = pytest.mark.skipif(os.environ.get("EDITOR_TEST_REAL_WINDOW") != "1",
                                reason="set EDITOR_TEST_REAL_WINDOW=1 to drive the real window")

NAME = "chapitre-du-lien"

# every message of the frame, kept to be read by the test
NOTES = """() => { window.__notes = []; const notify = Editor.notify;
  Editor.notify = (kind, text) => { window.__notes.push(String(text)); return notify(kind, text); }; }"""


class Precondition(Exception):
    pass


def test_a_failed_opening_forgets_the_place_of_its_link(browser, tmp_path):
    corpus = e38_pdfs.liens_pdf(tmp_path / "corpus")
    broken = tmp_path / "corpus" / "illisible.pdf"
    broken.write_bytes(b"this is not a PDF\n" * 20)
    with e31_window(corpus, tmp_path, browser.browser_type) as (proc, page, state):
        try:
            page.wait_for_function("Editor.state.doc && Editor.state.doc.name === 'liens.pdf'")
            assert page.evaluate("(p) => Editor.tabs.openLink(p, 2, %r)" % NAME, str(broken)) is True
            deadline = time.monotonic() + 20
            while len(_tabs(page)) != 2:
                assert time.monotonic() < deadline, _tabs(page)
                page.wait_for_timeout(100)
            frame = _frame(page, _tabs(page)[1]["port"])
            # precondition, read apart: the opening of the link failed, the tab is empty
            page.wait_for_timeout(3000)
            if frame.evaluate("!!Editor.state.doc") or _tabs(page)[1]["open"]:
                raise Precondition(f"the unreadable PDF opened: {_tabs(page)}")
            if frame.evaluate("typeof Editor.showLinkPage") != "function":
                raise Precondition("the frame has no Editor.showLinkPage")
            frame.evaluate(NOTES)
            # « Nouvelle page vierge » in that tab: what the host sends to an empty tab (blank)
            frame.evaluate("Editor.newBlank()")
            frame.wait_for_function("Editor.state.doc && Editor.state.doc.page_count === 1")
            page.wait_for_timeout(2500)
            notes = frame.evaluate("window.__notes")
            assert not [n for n in notes if NAME in n], (
                f"the blank page of the tab received the place of the link to {broken.name}: {notes}")
        finally:
            state["killed"] = True
            proc.kill()

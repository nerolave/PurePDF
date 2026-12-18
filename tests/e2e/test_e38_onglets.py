"""Step 38 with the tabs of step 34: a link to another PDF opens it in a tab, at its page
(recette 38, point 3), and the host refuses any path that does not end in .pdf.

Skipped unless EDITOR_TEST_REAL_WINDOW=1: it opens a real window on the desktop (WebView2, driven
by CDP), started by ``e31_window`` like the tests of step 34. The host (first tab) holds liens.pdf
of the corpus; its link « gotor_dict » names page 3 of autre.pdf, its neighbour.

* From the host: Editor.tabs.openLink, reached by the click on the link, opens autre.pdf in a
  second tab and that tab shows its page 3; liens.pdf stays in the first tab, unchanged.
* From a tab in a frame: the click there is the gesture « openLink » relayed to the host, which
  opens autre.pdf in a tab of its own; the frame keeps its document.
* A link to a PDF already open: its tab is activated and shows the page of the link, no new tab.
* The host refuses a path that does not end in .pdf, from Editor.tabs.openLink as from a gesture
  that a frame posts itself: no new tab, whatever the frame says.
"""

from __future__ import annotations

import os
import shutil

import pytest
from playwright.sync_api import expect

from fixtures import e38_pdfs
from test_e31_fermer_de_force import e31_window
from test_e34_onglets import _frame, _open, _pdf, _tabs, _wait_tabs

pytestmark = pytest.mark.skipif(os.environ.get("EDITOR_TEST_REAL_WINDOW") != "1",
                                reason="set EDITOR_TEST_REAL_WINDOW=1 to drive the real window")

KEYS = [k for k, *_ in e38_pdfs.LINKS]
REMOTE_PAGE = 2   # « gotor_dict »: /D [2 /XYZ 10 590 0] of autre.pdf


class Precondition(Exception):
    pass


def _click(page, where, key: str) -> None:
    """A click of the mouse at the centre of the link (the layer of the links lies under the image
    of the page, B07: the click is read at its place, as the user makes it). ``where`` is the page
    or the frame that shows the link; the box of a frame's element is in the page's coordinates."""
    zone = where.locator(f'.page-slot[data-page="0"] .e38-zone[data-id="{KEYS.index(key)}"]')
    expect(zone).to_have_count(1)
    zone.scroll_into_view_if_needed()
    box = zone.bounding_box()
    x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
    page.mouse.move(x, y)
    page.mouse.click(x, y)


def _port_of(tabs, name: str) -> int:
    return next(t["port"] for t in tabs if t["name"] == name)


def test_a_link_of_the_host_opens_the_other_pdf_in_a_new_tab_at_its_page(browser, tmp_path):
    corpus = e38_pdfs.liens_pdf(tmp_path / "corpus")
    with e31_window(corpus, tmp_path, browser.browser_type) as (proc, page, state):
        try:
            page.wait_for_function("Editor.state.doc.name === 'liens.pdf' && "
                                   "!!document.querySelector('.e38-zone')")
            if len(_tabs(page)) != 1 or not page.evaluate("typeof Editor.tabs.openLink") == "function":
                raise Precondition("the window has no single tab with Editor.tabs.openLink")
            _click(page, page, "gotor_dict")
            tabs = _wait_tabs(page, 2)
            assert [t["name"] for t in tabs] == ["liens.pdf", "autre.pdf"] and tabs[1]["active"], tabs
            frame = _frame(page, _port_of(tabs, "autre.pdf"))
            frame.wait_for_function("p => Editor.state.doc && Editor.state.page === p", arg=REMOTE_PAGE)
            assert page.evaluate("Editor.state.doc.name") == "liens.pdf"
            assert not page.evaluate("Editor.state.doc.modified")
        finally:
            state["killed"] = True
            proc.kill()


def test_a_link_in_a_frame_goes_to_the_host_and_opens_its_own_tab(browser, tmp_path):
    corpus = e38_pdfs.liens_pdf(tmp_path / "corpus")
    first = _pdf(tmp_path / "alpha.pdf", 2, "alpha")
    with e31_window(first, tmp_path, browser.browser_type) as (proc, page, state):
        try:
            _tabs_now, frame = _open(page, corpus, 2)
            frame.wait_for_function("!!document.querySelector('.e38-zone')")
            if frame.evaluate("typeof Editor.openLinkTab") != "function":
                raise Precondition("the frame has no Editor.openLinkTab")
            _click(page, frame, "gotor_dict")
            tabs = _wait_tabs(page, 3)
            assert [t["name"] for t in tabs] == ["alpha.pdf", "liens.pdf", "autre.pdf"] and tabs[2]["active"], tabs
            other = _frame(page, _port_of(tabs, "autre.pdf"))
            other.wait_for_function("p => Editor.state.doc && Editor.state.page === p", arg=REMOTE_PAGE)
            # the frame of the link keeps its document: the PDF of the link did not replace it
            assert frame.evaluate("Editor.state.doc.name") == "liens.pdf"
        finally:
            state["killed"] = True
            proc.kill()


def test_a_link_to_a_pdf_already_open_activates_its_tab_at_the_page(browser, tmp_path):
    corpus = e38_pdfs.liens_pdf(tmp_path / "corpus")
    with e31_window(corpus, tmp_path, browser.browser_type) as (proc, page, state):
        try:
            page.wait_for_function("!!document.querySelector('.e38-zone')")
            tabs, other = _open(page, tmp_path / "corpus" / "autre.pdf", 2)
            if other.evaluate("Editor.state.page") != 0:
                raise Precondition("autre.pdf does not open at its first page")
            page.evaluate("Editor.tabs.activate(0)")
            expect(page.locator("#e34-frames")).to_be_hidden()
            _click(page, page, "gotor_dict")
            other.wait_for_function("p => Editor.state.page === p", arg=REMOTE_PAGE)
            tabs = _tabs(page)
            assert len(tabs) == 2 and tabs[1]["active"] and tabs[1]["name"] == "autre.pdf", tabs
        finally:
            state["killed"] = True
            proc.kill()


def test_the_host_refuses_a_path_that_is_not_a_pdf(browser, tmp_path):
    corpus = e38_pdfs.liens_pdf(tmp_path / "corpus")
    first = _pdf(tmp_path / "alpha.pdf", 2, "alpha")
    # a real file, readable, that is not named .pdf: only its name is refused
    disguised = tmp_path / "corpus" / "autre.pdf.exe"
    shutil.copyfile(tmp_path / "corpus" / "autre.pdf", disguised)
    with e31_window(first, tmp_path, browser.browser_type) as (proc, page, state):
        try:
            _tabs_now, frame = _open(page, corpus, 2)
            # precondition: the same gesture, with a .pdf, opens a tab (the refusal is the name's)
            frame.evaluate("""(p) => window.parent.postMessage({e34: true, type: 'gesture', kind: 'openLink',
                                path: p, page: 1, name: null}, '*')""", str(tmp_path / "corpus" / "autre.pdf"))
            tabs = _wait_tabs(page, 3)
            if tabs[2]["name"] != "autre.pdf":
                raise Precondition(f"the gesture openLink with a .pdf gave {tabs}")
            page.evaluate("Editor.tabs.close(2)")
            _wait_tabs(page, 2)
            answer = page.evaluate("(p) => Editor.tabs.openLink(p, 0, null)", str(disguised))
            for path in (str(disguised), r"C:\Windows\System32\notepad.exe", str(tmp_path / "corpus")):
                frame.evaluate("""(p) => window.parent.postMessage({e34: true, type: 'gesture', kind: 'openLink',
                                    path: p, page: 0, name: null}, '*')""", path)
            page.wait_for_timeout(3000)
            tabs = _tabs(page)
            assert answer is False and [t["name"] for t in tabs] == ["alpha.pdf", "liens.pdf"], (answer, tabs)
        finally:
            state["killed"] = True
            proc.kill()

"""Step 34, defect: with a document of a second tab shown, the Tab key never reaches the bar of tabs;
it stops on a button of the first tab's toolbar, hidden under the document shown (recette 34,
points 1 and 4: a tab reached and changed with the keyboard).

The tab shown is an iframe that covers the page of the window (the first tab) without making it
inert. Tab from the last element of the iframe leaves it for the first button of the hidden page
(« Nouvelle page vierge » of the first tab): the focus is on an element the user cannot see. The
next Tab is caught by the host and sent back into the iframe, so that the loop goes iframe, hidden
button, iframe again: the bar, after the iframe in the order of the page, is never reached.

Expected: Tab never puts the focus on an element of a tab that is not shown, and reaches the bar.
Skipped unless EDITOR_TEST_REAL_WINDOW=1.

The window in front (fix of 2026-11-29): the bar stands before the frames in the page, so Tab from
the last stop of the iframe leaves the page by its end; WebView2 hands the focus to the window,
which gives it back to the page by its beginning, the bar. A window that is not the one in front
gives nothing back: the focus stays outside the page and no press of Tab moves it any more (probes
of 2026-11-29: 3 runs of 3 with another window put in front, 2 of 6 under the load of 16 busy
processes, each one lost at the press that leaves the iframe, the 22nd). The test puts the window
in front before its first press, and names the window in front when the bar is not reached.

Walked again (fix of 2026-11-30): another window that takes the front for an instant during the
walk (a browser of a test run beside the suite, a notification) loses the focus for good, and the
proof of step 48 fell on it once in 5398 tests, with 8 runs of 9 green on its branch and 6 of 6 on
main. A walk that never reaches the bar is started again, twice at most, the window put in front
again; a stop on a hidden element fails at once, in any walk.
"""

from __future__ import annotations

import ctypes
import os

import pytest

import test_e22_fenetre_reelle as real_window
from test_e31_fermer_de_force import e31_window
from test_e34_onglets import _open, _pdf, _tabs

pytestmark = pytest.mark.skipif(os.environ.get("EDITOR_TEST_REAL_WINDOW") != "1",
                                reason="set EDITOR_TEST_REAL_WINDOW=1 to drive the real window")

# the element of the host that has the focus: the bar, the iframe, the body, or another one (hidden)
WHERE = """() => { const a = document.activeElement;
  if (!a || a === document.body) return 'body';
  if (a.closest('#e34-bar')) return 'bar';
  if (a.tagName === 'IFRAME') return 'iframe';
  return 'host:' + (a.id || a.tagName) + ':' + (a.getAttribute('aria-label') || a.title || ''); }"""


class Precondition(Exception):
    pass


def _front_title() -> str:
    return real_window._title(ctypes.windll.user32.GetForegroundWindow())


def _in_front(pid: int) -> None:
    """The window of the application is the one in front, as it is for a user who presses Tab.
    Under the lock screen of Windows no window can be put in front: the test goes on as before."""
    windows = real_window._windows(pid)
    if not windows:
        raise Precondition("no window of the application")
    if real_window._locked():
        return
    if not real_window._to_front(max(windows, key=real_window._area)):
        raise Precondition(f"the window could not be put in front, held by {_front_title()!r}")


def test_tab_from_a_second_tab_reaches_the_bar_and_nothing_hidden(browser, tmp_path):
    a = _pdf(tmp_path / "premier.pdf", 2)
    b = _pdf(tmp_path / "second.pdf", 2)
    with e31_window(a, tmp_path, browser.browser_type) as (proc, page, _state):
        _tabs_b, frame = _open(page, b, 2)
        walks = []
        for _walk in range(3):  # a walk lost to a stolen foreground is walked again
            _in_front(proc.pid)
            frame.locator("#viewer").click(position={"x": 5, "y": 5})
            if ([t["name"] for t in _tabs(page) if t["active"]] != ["second.pdf"]
                    or page.evaluate(WHERE) != "iframe"):
                raise Precondition("the second tab is not shown with the focus in it")
            places = []
            for _ in range(150):  # stops counted under the load of a suite: more than 60 there
                page.keyboard.press("Tab")
                page.wait_for_timeout(50)
                places.append(page.evaluate(WHERE))
                if places[-1] == "bar":
                    break
            walks.append(places)
            hidden = sorted({p for p in places if p.startswith("host:")})
            assert not hidden, f"Tab put the focus on elements of the hidden first tab: {hidden}"
            if "bar" in places:
                break
        assert "bar" in walks[-1], (f"150 presses of Tab never reached the bar in {len(walks)} walks: "
                                    f"{walks[-1][-6:]} (window in front: {_front_title()!r})")

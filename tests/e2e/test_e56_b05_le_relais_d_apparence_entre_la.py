"""Step 56, security pass of the turn 3: a relayed look with an unknown value is put on <html>.

Defect: the relay of the look between the window and its tabs (app/static/onglets.js, lookFrom) checks
a value only against /^[a-z][a-z-]{0,39}$/, not against the accents and backgrounds that exist, and
options.js checks a relayed value only while its first reading of /api/options runs. So a message
« look » from the window to a tab with accent « zzz » is put on the <html> of that tab as
data-accent="zzz"; the tab then tells it back in its state, and the window puts it on its own <html>
too. The property asked of the pass: « un message reçu par une page d'onglet ou par la fenêtre (relais
de l'accent et des fonds) qui porte une valeur inconnue [...] ne pose rien sur <html> ».

The sender here is the window itself (the origin and the source the tab trusts): the checks of origin
hold; only the check of the value is missing.

Expected: after the message, data-accent, data-fond and data-fond-clair of the tab and of the window
keep their known values.
"""

from __future__ import annotations

import time

import pytest

from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401
from test_e56_onglets import _frame, _pdf, _wait_look, _wait_tabs, window_page  # noqa: F401

LOOK = ("[document.documentElement.dataset.accent, document.documentElement.dataset.fond, "
        "document.documentElement.dataset.fondClair]")
KNOWN = ["bleu-electrique", "graphite", "papier"]


def test_an_unknown_look_relayed_is_never_put_on_html(window_page, tmp_path):
    page = window_page
    page.evaluate("(p) => Editor.tabs.openPath(p)", str(_pdf(tmp_path / "alpha.pdf", "alpha")))
    _wait_tabs(page, 1)
    page.evaluate("(p) => Editor.tabs.openPath(p)", str(_pdf(tmp_path / "beta.pdf", "beta")))
    tabs = _wait_tabs(page, 2)
    frames = [_frame(page, t["port"]) for t in tabs if t["kind"] == "frame"]
    assert len(frames) == 1
    tab = frames[0]
    for target in (page, tab):                  # precondition: both read the defaults first
        _wait_look(target, KNOWN)

    # the window posts to its tab, at the origin of the tab, as onglets.js does (send)
    origin = tab.evaluate("location.origin")
    page.evaluate("""(origin) => {
        const f = [...document.querySelectorAll('iframe')].find((x) => x.src.startsWith(origin));
        f.contentWindow.postMessage({ e34: true, type: 'look', accent: 'zzz', fond: 'zzz', fondClair: 'zzz' }, origin);
    }""", origin)
    time.sleep(1.5)                             # past the next state of the tab (every 500 ms)
    seen = {"tab": tab.evaluate(LOOK), "window": page.evaluate(LOOK)}
    assert seen == {"tab": KNOWN, "window": KNOWN}, seen

"""B04 of step 34: restart_engine with an empty or non-text argument restarted the first child.

Expected (recette 34, point 8): « Fermer de force » restarts only the child named by its token; an
argument that names none (empty, object, number) restarts nothing. Only an absent token (None, the
page of step 31) still names the first child.
"""

from __future__ import annotations

import pytest

import app.window as appwin


class _Fake:
    def __init__(self, token):
        self.current = (1, token)
        self.restarted = 0

    def restart(self, token):
        self.restarted += 1
        return "http://127.0.0.1:1/#token=x&forced=1"


@pytest.mark.parametrize("given", ["", {}, [], 0, 12, False])
def test_an_argument_that_names_no_token_restarts_nothing(given):
    first = _Fake("first-token")
    tabs = appwin._Tabs(first)
    if tabs.find("first-token") is not first:
        raise RuntimeError("precondition: the first child is known by its token")
    with pytest.raises(RuntimeError):
        tabs.restart(given)
    assert first.restarted == 0


def test_no_token_still_names_the_first_child():
    first = _Fake("first-token")
    tabs = appwin._Tabs(first)
    tabs.restart(None)
    assert first.restarted == 1

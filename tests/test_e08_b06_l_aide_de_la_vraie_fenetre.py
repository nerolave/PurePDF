"""B06 of step 08: the helper of the real window looked for the page of the editor too early.

Defect: in the net of round 1 (loaded machine), ``real_window`` of
tests/fixtures/e08_fenetre.py raised "the page of the editor is not in the window"
right after ``connect_over_cdp``: the CDP target exists before the page
http://127.0.0.1 is loaded in it, and the helper looked once.

Expected: the helper polls, bounded, until the page of the editor is in a context,
and fails past its bound with a clear message. Proved without a window: a fake
browser whose page of the editor appears at the third look.
"""

from __future__ import annotations

import pytest

from fixtures import e08_fenetre


class FakePage:
    def __init__(self, url: str):
        self.url = url
        self.waits = 0

    def wait_for_timeout(self, ms: float) -> None:
        self.waits += 1


class FakeContext:
    def __init__(self, pages: list):
        self.pages = pages

    def wait_for_event(self, name: str, timeout: float = 0):
        raise TimeoutError(name)


class FakeBrowser:
    """No context at the first look, a blank page at the second, the editor at the third."""

    def __init__(self, editor_at: int = 3):
        self.looks = 0
        self.editor_at = editor_at
        self.blank = FakePage("about:blank")
        self.editor = FakePage("http://127.0.0.1:5000/#token=x")

    @property
    def contexts(self) -> list:
        self.looks += 1
        if self.looks < 2:
            return []
        if self.looks < self.editor_at:
            return [FakeContext([self.blank])]
        return [FakeContext([self.blank, self.editor])]


def test_the_page_of_the_editor_is_awaited_until_it_is_loaded():
    browser = FakeBrowser()
    assert e08_fenetre.editor_page(browser) is browser.editor


def test_the_wait_fails_past_its_bound_with_a_clear_message(monkeypatch):
    now = [0.0]
    monkeypatch.setattr(e08_fenetre.time, "monotonic", lambda: now[0])
    monkeypatch.setattr(e08_fenetre.time, "sleep", lambda s: now.__setitem__(0, now[0] + s))

    class Never(FakeBrowser):
        @property
        def contexts(self):
            now[0] += 0.25
            return [FakeContext([self.blank])]

    with pytest.raises(AssertionError, match="20 s"):
        e08_fenetre.editor_page(Never())

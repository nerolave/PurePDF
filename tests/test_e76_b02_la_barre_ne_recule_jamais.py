"""B02 of step 76: the bar of the start window never goes back when a step comes while it still slides
towards the one before. The native window is real and stays hidden."""

from __future__ import annotations

import sys
import time

import pytest

from app import demarrage


@pytest.mark.skipif(sys.platform != "win32", reason="the start window exists on Windows only")
def test_the_bar_never_goes_back(monkeypatch, caplog):
    seen = []

    class Painter(demarrage.Painter):
        def draw(self, bits, progress, status, since):
            seen.append(progress)
            super().draw(bits, progress, status, since)

    monkeypatch.setattr(demarrage, "Painter", Painter)
    monkeypatch.setattr(demarrage, "_SHOW", 0)
    monkeypatch.setattr(demarrage, "SLIDE", 1.0)  # longer, so that a slow PC still cuts the slide short

    def until(condition):
        limit = time.monotonic() + 10
        while not condition() and time.monotonic() < limit:
            time.sleep(0.005)
        assert condition(), (seen[-5:], caplog.text)

    start, middle, end = (demarrage.STEPS[name][0] for name in ("start", "platform", "window"))
    splash = demarrage.Splash()
    splash.open()
    try:
        until(lambda: splash._window)
        splash.step("platform")
        until(lambda: seen[-1] > start + 0.5 * (middle - start))
        assert seen[-1] < middle, "the first slide was over: nothing was cut short"
        splash.step("window")
        until(lambda: seen[-1] >= end)
    finally:
        splash.close()
        until(lambda: splash._window is None)
    assert seen == sorted(seen), [pair for pair in zip(seen, seen[1:]) if pair[0] > pair[1]]

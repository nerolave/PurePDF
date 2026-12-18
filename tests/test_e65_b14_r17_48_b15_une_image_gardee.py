"""Step 65, B14 (48/B15, point 17 of the recipe): a kept image too large is refused before it is
read whole.

``signature_gardee._state`` read ``signature_gardee.png`` whole (``read_bytes``) and only then
compared its length to ``overlay.MAX_IMAGE_BYTES``: an image of several gigabytes put in the folder
of the preferences was loaded in memory (a MemoryError at worst). Expected: its size is known
before any read (as ``overlay.load_image_path`` does), and the kept signature reads as none.
"""

from __future__ import annotations

import json
import tracemalloc

import pytest

from app.engine import overlay
from app.routes import signature_gardee
from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401 - autouse: never the real folder of the preferences


@pytest.fixture
def folder(tmp_path, monkeypatch):
    target = tmp_path / "prefs" / "preferences.json"
    monkeypatch.setenv("EDITEUR_PDF_PREFERENCES", str(target))
    target.parent.mkdir(parents=True)
    return target.parent


def test_a_huge_kept_image_is_refused_before_it_is_read(folder):
    (folder / "signature_gardee.json").write_text(json.dumps(
        {"kind": "draw", "format": "png", "width": 100, "height": 30}), encoding="utf-8")
    size = 2 * overlay.MAX_IMAGE_BYTES
    with open(folder / "signature_gardee.png", "wb") as handle:
        handle.write(b"\x89PNG\r\n\x1a\n")
        handle.truncate(size)
    tracemalloc.start()
    try:
        answer = signature_gardee.state()
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert answer == {"signature": None}
    assert peak < overlay.MAX_IMAGE_BYTES // 4, f"{peak} bytes taken to refuse an image of {size} bytes"

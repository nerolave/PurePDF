"""Step 79, B11: the first signature forgotten, the write that puts the next one in its place refused (disk full,
say): nothing is lost, but a version before step 79, which reads only the first place, finds no signature until
the next one is kept. Expected: the first place is taken as soon as the store can be written.
"""

from __future__ import annotations

import base64

import pymupdf
import pytest

from app.routes import signature_gardee


def _url(shade: int) -> str:
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 60, 20), True)
    pix.set_rect(pix.irect, (255, 255, 255, 0))  # a transparent background, as a drawn signature has
    pix.set_rect(pymupdf.IRect(10, 5, 40, 15), (shade, 30, 30, 255))
    return "data:image/png;base64," + base64.b64encode(pix.tobytes("png")).decode("ascii")


@pytest.mark.xfail(strict=True, raises=AssertionError, reason="B11 carried over to the hardening step")
def test_the_first_place_is_taken_at_the_next_write_after_a_refused_promotion(tmp_path, monkeypatch):
    monkeypatch.setenv("EDITEUR_PDF_PREFERENCES", str(tmp_path / "prefs" / "preferences.json"))
    for shade, name in ((10, "Alice"), (200, "Bob")):
        signature_gardee.keep({"kind": "draw", "width": 100, "height": 30, "png": _url(shade), "name": name})

    def refused(temp, target):
        raise OSError(28, "No space left on device")

    with monkeypatch.context() as full:
        full.setattr(signature_gardee, "replace_flushed", refused)
        signature_gardee.forget_one("premiere")
    (bob,) = signature_gardee.get_list()["signatures"]
    signature_gardee.set_size({"id": bob["id"], "width": 80, "height": 25})  # used again: a write that works
    assert signature_gardee.json_path().exists()

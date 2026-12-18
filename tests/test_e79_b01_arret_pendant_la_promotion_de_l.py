"""Step 79, B01: a stop while the heir takes the place of the first signature forgotten mixed the two.

``forget_one`` wrote the image of the heir over the one of the first (same format), then the description:
stopped between the two, the store kept the description of the forgotten signature (a typed name, say) with
the image of the heir, for good. Expected, wherever the stop falls: the first one whole or gone, the heir
whole, never the description of one with the image of the other.
"""

from __future__ import annotations

import base64

import pymupdf
import pytest

from app.routes import signature_gardee


class Stopped(BaseException):
    """The process ends here: no handler of the route may run its course on it."""


def _url(shade: int) -> str:
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 60, 20), True)
    pix.set_rect(pix.irect, (255, 255, 255, 0))  # a transparent background, as a drawn signature has
    pix.set_rect(pymupdf.IRect(10, 5, 40, 15), (shade, 30, 30, 255))
    return "data:image/png;base64," + base64.b64encode(pix.tobytes("png")).decode("ascii")


@pytest.mark.parametrize("stop_at", [1, 2, 3])
def test_a_stop_during_the_promotion_never_mixes_two_signatures(tmp_path, monkeypatch, stop_at):
    monkeypatch.setenv("EDITEUR_PDF_PREFERENCES", str(tmp_path / "prefs" / "preferences.json"))
    for shade, name in ((10, "Alice"), (200, "Bob")):
        signature_gardee.keep({"kind": "draw", "width": 100, "height": 30, "png": _url(shade), "name": name})
    before = {s["name"]: s["image"] for s in signature_gardee.get_list()["signatures"]}
    assert set(before) == {"Alice", "Bob"} and before["Alice"] != before["Bob"]  # the decor

    real, calls = signature_gardee.replace_flushed, []

    def stopping(temp, target):
        calls.append(target)
        if len(calls) == stop_at:
            raise Stopped
        real(temp, target)

    monkeypatch.setattr(signature_gardee, "replace_flushed", stopping)
    try:
        signature_gardee.forget_one("premiere")
    except Stopped:
        pass
    monkeypatch.setattr(signature_gardee, "replace_flushed", real)
    after = [(s["name"], s["image"]) for s in signature_gardee.get_list()["signatures"]]
    assert all(before[name] == image for name, image in after), [name for name, _ in after]
    assert [name for name, _ in after].count("Bob") == 1

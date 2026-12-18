"""Step 79, B07: a stop between the image and the description of the heir of the first signature, then this
heir forgotten: the image laid in the place of the first stayed on the PC with nothing listed any more.
Expected: forgetting the last signature leaves no file of it.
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


class Stopped(BaseException):
    """The process ends here: no handler of the route may run its course on it."""


def test_no_image_is_left_once_the_heir_of_a_stopped_promotion_is_forgotten(tmp_path, monkeypatch):
    folder = tmp_path / "prefs"
    monkeypatch.setenv("EDITEUR_PDF_PREFERENCES", str(folder / "preferences.json"))
    for shade, name in ((10, "Alice"), (200, "Bob")):
        signature_gardee.keep({"kind": "draw", "width": 100, "height": 30, "png": _url(shade), "name": name})
    real = signature_gardee.replace_flushed

    def stopping(temp, target):
        if target == signature_gardee.json_path():
            raise Stopped
        real(temp, target)

    monkeypatch.setattr(signature_gardee, "replace_flushed", stopping)
    with pytest.raises(Stopped):
        signature_gardee.forget_one("premiere")
    monkeypatch.setattr(signature_gardee, "replace_flushed", real)
    (bob,) = signature_gardee.get_list()["signatures"]
    assert bob["name"] == "Bob" and (folder / "signature_gardee.png").exists()  # the decor: the stray image
    signature_gardee.forget_one(bob["id"])
    assert [p.name for p in folder.iterdir() if p.suffix != ".lock"] == []

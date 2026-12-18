"""Step 79, B02: « Oublier » with an image held for an instant by another program (antivirus, backup) removed
the descriptions all the same: the image stayed on the PC, nothing was listed any more, and « Réessayez »
could not be done. Expected, as in 1.42: a signature whose image could not be removed stays listed, and the
same call works once the image is free.
"""

from __future__ import annotations

import base64
import os

import pymupdf
import pytest

from app.engine.document import DocumentError
from app.routes import signature_gardee


def _url(shade: int) -> str:
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 60, 20), True)
    pix.set_rect(pix.irect, (255, 255, 255, 0))  # a transparent background, as a drawn signature has
    pix.set_rect(pymupdf.IRect(10, 5, 40, 15), (shade, 30, 30, 255))
    return "data:image/png;base64," + base64.b64encode(pix.tobytes("png")).decode("ascii")


@pytest.mark.skipif(os.name != "nt", reason="only Windows refuses to remove an open file")
@pytest.mark.parametrize("one", [False, True], ids=["all", "one"])
@pytest.mark.parametrize("held", [0, 1], ids=["first", "other"])
def test_a_signature_whose_image_is_held_stays_listed_until_it_can_be_forgotten(tmp_path, monkeypatch, held, one):
    folder = tmp_path / "prefs"
    monkeypatch.setenv("EDITEUR_PDF_PREFERENCES", str(folder / "preferences.json"))
    for shade in (10, 200):
        signature_gardee.keep({"kind": "draw", "width": 100, "height": 30, "png": _url(shade)})
    first, other = sorted(signature_gardee.get_list()["signatures"], key=lambda s: s["id"] != "premiere")
    target = (first, other)[held]
    image = folder / ("signature_gardee.png" if held == 0 else f"signatures_gardees-{other['id']}.png")
    forget = (lambda: signature_gardee.forget_one(target["id"])) if one else signature_gardee.forget
    with open(image, "rb"):
        with pytest.raises(DocumentError) as refused:
            forget()
        assert refused.value.code == "signature_gardee_write_failed"
    assert target["id"] in [s["id"] for s in signature_gardee.get_list()["signatures"]]
    forget()
    assert target["id"] not in [s["id"] for s in signature_gardee.get_list()["signatures"]]
    if not one:
        assert [p.name for p in folder.iterdir() if p.suffix != ".lock"] == []

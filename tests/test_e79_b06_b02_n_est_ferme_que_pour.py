"""Step 79, B06: a description held for an instant by another program (antivirus, backup) during « Oublier »:
the images were already removed, so the refused signature was no more listed while its name stayed on the PC,
out of reach. Expected: a refused « Oublier » changes nothing at all, and works once the file is free.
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
@pytest.mark.parametrize("kept, held, one", [
    (1, "signature_gardee.json", None),
    (2, "signature_gardee.json", None),
    (2, "signatures_gardees.json", None),
    (2, "signature_gardee.json", "Alice"),
    (2, "signatures_gardees.json", "Bob"),
    (3, "signatures_gardees.json", "Bob"),
])
def test_a_refused_forgetting_changes_nothing_and_can_be_done_again(tmp_path, monkeypatch, kept, held, one):
    folder = tmp_path / "prefs"
    monkeypatch.setenv("EDITEUR_PDF_PREFERENCES", str(folder / "preferences.json"))
    for shade, name in list(zip((10, 100, 200), ("Alice", "Bob", "Chloe")))[:kept]:
        signature_gardee.keep({"kind": "draw", "width": 100, "height": 30, "png": _url(shade), "name": name})

    def files():
        return {p.name: p.read_bytes() for p in folder.iterdir() if p.suffix != ".lock"}

    listed, stored = signature_gardee.get_list(), files()
    target = next((s["id"] for s in listed["signatures"] if s["name"] == one), None)
    forget = (lambda: signature_gardee.forget_one(target)) if one else signature_gardee.forget
    with open(folder / held, "rb"):
        with pytest.raises(DocumentError) as refused:
            forget()
        assert refused.value.code == "signature_gardee_write_failed"
    assert signature_gardee.get_list() == listed and files() == stored
    forget()
    left = {s["name"] for s in signature_gardee.get_list()["signatures"]}
    assert left == ({s["name"] for s in listed["signatures"]} - {one} if one else set())
    assert len([n for n in files() if not n.endswith(".json")]) == len(left)

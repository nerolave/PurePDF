"""Step 97, security pass: the description of the first kept signature damaged by a hand edit (a comma lost in the
Notepad), its image is intact. Using the other signature now writes over both files of the first one, which
cannot be repaired any more. On main, using another signature left them alone."""

from __future__ import annotations

import base64

import pymupdf

from app.routes import signature_gardee


def _url(shade: int) -> str:
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 60, 20), True)
    pix.set_rect(pix.irect, (255, 255, 255, 0))
    pix.set_rect(pymupdf.IRect(10, 5, 40, 15), (shade, 30, 30, 255))
    return "data:image/png;base64," + base64.b64encode(pix.tobytes("png")).decode("ascii")


def test_using_another_signature_leaves_the_damaged_first_one_on_the_disk(tmp_path, monkeypatch):
    monkeypatch.setenv("EDITEUR_PDF_PREFERENCES", str(tmp_path / "prefs" / "preferences.json"))
    for shade, name in ((10, "Alice"), (200, "Bob")):
        signature_gardee.keep({"kind": "draw", "width": 100, "height": 30, "png": _url(shade), "name": name})
    where = signature_gardee.json_path()
    image = signature_gardee.image_path("png")
    alice = image.read_bytes()
    good = where.read_bytes()
    where.write_bytes(good.replace(b",", b"", 1))  # one comma lost: no JSON any more

    (bob,) = signature_gardee.get_list()["signatures"]
    signature_gardee.set_size({"id": bob["id"], "width": 80, "height": 25})

    assert image.read_bytes() == alice, "the image of Alice was replaced by the one of Bob"
    where.write_bytes(good)  # the comma put back
    assert {s["name"] for s in signature_gardee.get_list()["signatures"]} == {"Alice", "Bob"}

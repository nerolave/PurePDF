"""Step 76, points 2, 6 and 8 of the recipe: the weight and the definition of the images."""

from __future__ import annotations

import struct
from pathlib import Path

import pymupdf
import pytest

ROOT = Path(__file__).resolve().parents[1]
BRAND = ROOT / "app" / "static"
PACKAGING = ROOT / "packaging"
ICONS = {"app": ROOT / "app" / "EditeurPDF.ico", "document": ROOT / "app" / "EditeurPDF-document.ico",
         "installer": PACKAGING / "marque" / "installeur.ico"}
SIZES = {16, 20, 24, 30, 32, 36, 40, 48, 60, 64, 72, 96, 128, 256}


@pytest.mark.parametrize("name", ICONS)
def test_each_icon_holds_every_size_windows_asks_for(name):
    data = ICONS[name].read_bytes()
    _, kind, count = struct.unpack_from("<HHH", data)
    sizes = set()
    for n in range(count):
        width, _h, _c, _r, _p, bits, length, offset = struct.unpack_from("<BBBBHHII", data, 6 + 16 * n)
        image = data[offset:offset + length]
        side = width or 256
        assert bits == 32
        if image.startswith(b"\x89PNG"):  # the true size of the picture, not only its label
            assert struct.unpack_from(">II", image, 16) == (side, side)
        else:
            assert struct.unpack_from("<ii", image, 4) == (side, 2 * side)
        sizes.add(side)
    assert kind == 1 and sizes == SIZES


def test_the_images_carried_by_the_application_weigh_less_than_3_mb():
    files = sorted(BRAND.rglob("*.png"))
    assert {"logo.png", "demarrage.png"} <= {p.name for p in files}
    weight = sum(p.stat().st_size for p in [*files, ICONS["app"], ICONS["document"]])
    assert weight <= 3 * 1024 * 1024, weight


def test_the_logo_is_transparent_and_large_enough_for_every_place_it_shows():
    logo = pymupdf.Pixmap(str(BRAND / "logo.png"))
    assert logo.alpha and logo.width == logo.height >= 2 * 415  # 415 px in the start window at 100 %
    assert logo.pixel(0, 0)[3] == 0


def test_the_wizard_has_its_pictures_for_every_scale():
    script = (PACKAGING / "EditeurPDF.iss").read_text(encoding="utf-8-sig").splitlines()
    for directive, name, base in (("WizardImageFile", "bandeau", (164, 314)),
                                  ("WizardSmallImageFile", "logo", (58, 58))):
        assert rf"{directive}=marque\assistant\{name}-*.png" in script
        for scale in (100, 125, 150, 175, 200, 250, 300):
            picture = pymupdf.Pixmap(str(PACKAGING / "marque" / "assistant" / f"{name}-{scale}.png"))
            assert (picture.width, picture.height) == tuple(round(side * scale / 100) for side in base)

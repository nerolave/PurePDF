"""Fix icones: the icon of the application and the icon of a PDF file, drawn size by size.

packaging/make_icons.py makes the icons at every size Windows asks for, drawn on the pixel grid
under 48 px (step 76: the folded P of PurePDF), and writes app/EditeurPDF.ico (the application:
exe, shortcuts), app/EditeurPDF-document.ico (a PDF file opened by default with the editor) and
packaging/marque/installeur.ico (the installer). These tests
read the files of the repository: every size is there, each image has the size its entry
says, the files are the ones the script draws today, the small sizes are sharp to the
pixel, and Windows itself loads every size. The installer side (which icon goes where)
is in test_e14_installeur.py.
"""

from __future__ import annotations

import ctypes
import importlib.util
import struct
import sys
from pathlib import Path

import pymupdf
import pytest

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("fix_icones_make_icons", ROOT / "packaging" / "make_icons.py")
make_icons = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(make_icons)

ICONS = [("app", make_icons.APP_ICO, make_icons.app_icon),
         ("document", make_icons.DOCUMENT_ICO, make_icons.document_icon),
         ("setup", make_icons.SETUP_ICO, make_icons.setup_icon)]
IDS = [name for name, *_ in ICONS]
REDRAW = r"run .venv\Scripts\python.exe packaging\make_icons.py and commit the three files"
PNG = b"\x89PNG\r\n\x1a\n"

ORANGE, TILE, RIM = (0xFF, 0x55, 0x00, 255), (0x17, 0x18, 0x1B, 255), (0x66, 0x6A, 0x72, 255)
WHITE, EDGE, LINE = (255, 255, 255, 255), (0x7D, 0x85, 0x8F, 255), (0xA9, 0xB3, 0xBE, 255)


def _images(path: Path) -> dict[int, bytes]:
    """The images of an .ico file by the size its directory gives them."""
    data = path.read_bytes()
    reserved, kind, count = struct.unpack_from("<HHH", data)
    assert (reserved, kind) == (0, 1), "not an icon file"
    images = {}
    for i in range(count):
        width, height, _colours, _zero, planes, bits, size, offset = struct.unpack_from("<BBBBHHII", data, 6 + 16 * i)
        assert width == height and (planes, bits) == (1, 32)
        images[width or 256] = data[offset:offset + size]
    assert len(images) == count, "a size twice"
    return images


def _pixels(png: bytes) -> pymupdf.Pixmap:
    pixmap = pymupdf.Pixmap(png)
    assert pixmap.alpha and pixmap.n == 4, "an image of an icon carries its transparency"
    return pixmap


def test_sizes_cover_what_windows_asks_from_100_to_200_percent():
    asked = {base * scale // 100 for base in (16, 24, 32, 48) for scale in (100, 125, 150, 200)}
    assert asked <= set(make_icons.SIZES) and 256 in make_icons.SIZES


@pytest.mark.parametrize("name, ico, draw", ICONS, ids=IDS)
def test_each_ico_holds_every_size_as_a_png_of_that_size(name, ico, draw):
    images = _images(ico)
    assert tuple(sorted(images)) == make_icons.SIZES
    for size, png in images.items():
        assert png.startswith(PNG), size
        pixmap = _pixels(png)
        assert (pixmap.width, pixmap.height) == (size, size)
        assert pixmap.pixel(0, 0)[3] == 0, f"{size}: the corner is transparent"


@pytest.mark.parametrize("name, ico, draw", ICONS, ids=IDS)
def test_the_files_are_the_ones_the_script_draws(name, ico, draw):
    for size, png in _images(ico).items():
        fresh = _pixels(make_icons.png(draw(size)))
        assert _pixels(png).samples == fresh.samples, f"{name} {size} px: {REDRAW}"


def _is_orange(pixel: tuple) -> bool:
    red, green, blue, alpha = pixel
    return alpha == 255 and red > 190 and red - blue > 150 and green < 180


def test_the_small_application_icon_is_sharp_to_the_pixel():
    pixmap = _pixels(_images(make_icons.APP_ICO)[16])
    assert pixmap.pixel(8, 0) == pixmap.pixel(0, 8) == RIM  # a rim all around the tile
    assert pixmap.pixel(8, 1) == TILE                       # which fills the 16 pixels
    rows = ["".join("#" if _is_orange(pixmap.pixel(x, y)) else "." for x in range(4, 13)) for y in range(2, 14)]
    assert rows[2:7] == ["###....##"] * 5, rows      # the stem, the hole of the P, its bowl
    assert all(row[:3] == "###" for row in rows[:10]), rows
    assert all(row[3:] == "......" for row in rows[9:]), rows


def test_the_small_document_icon_spells_pdf_dot_by_dot():
    pixmap = _pixels(_images(make_icons.DOCUMENT_ICO)[16])
    assert pixmap.pixel(1, 2) == ORANGE                     # the label
    assert pixmap.pixel(15, 12) == pixmap.pixel(5, 15) == EDGE  # the edge of the page
    assert pixmap.pixel(5, 10) == WHITE and pixmap.pixel(5, 11) == LINE  # its paper, its text
    rows = ["".join("#" if pixmap.pixel(x, y) == WHITE else "." for x in range(2, 13)) for y in range(3, 8)]
    assert rows == ["##..##..###",
                    "#.#.#.#.#..",
                    "##..#.#.##.",
                    "#...#.#.#..",
                    "#...##..#.."], rows


def test_the_document_icon_shows_a_page_its_orange_label_and_the_tile():
    pixmap = _pixels(_images(make_icons.DOCUMENT_ICO)[256])
    assert pixmap.pixel(170, 50) == WHITE    # the page
    assert pixmap.pixel(30, 60) == ORANGE    # the label, out of the page on the left
    assert max(pixmap.pixel(90, 200)[:3]) < 70  # the dark tile of the application
    assert pixmap.pixel(2, 128)[3] == 0      # nothing beside


@pytest.mark.parametrize("size", [16, 20, 24, 32])
def test_the_two_icons_are_told_apart_at_the_small_sizes(size):
    """The application is dark, a PDF file is white: more than half of their pixels differ widely."""
    app, document = (_pixels(_images(path)[size]) for path in (make_icons.APP_ICO, make_icons.DOCUMENT_ICO))
    apart = sum(abs(sum(app.pixel(x, y)[:3]) - sum(document.pixel(x, y)[:3])) > 240
                for x in range(size) for y in range(size))
    assert apart > size * size / 2, apart


@pytest.mark.skipif(sys.platform != "win32", reason="Windows only")
@pytest.mark.parametrize("name, ico, draw", ICONS, ids=IDS)
def test_windows_loads_every_size_of_each_icon(name, ico, draw):
    from ctypes import wintypes

    class IconInfo(ctypes.Structure):
        _fields_ = [("fIcon", wintypes.BOOL), ("xHotspot", wintypes.DWORD), ("yHotspot", wintypes.DWORD),
                    ("hbmMask", wintypes.HBITMAP), ("hbmColor", wintypes.HBITMAP)]

    class Bitmap(ctypes.Structure):
        _fields_ = [("bmType", wintypes.LONG), ("bmWidth", wintypes.LONG), ("bmHeight", wintypes.LONG),
                    ("bmWidthBytes", wintypes.LONG), ("bmPlanes", wintypes.WORD), ("bmBitsPixel", wintypes.WORD),
                    ("bmBits", wintypes.LPVOID)]

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)
    user32.LoadImageW.restype = wintypes.HANDLE
    user32.LoadImageW.argtypes = [wintypes.HINSTANCE, wintypes.LPCWSTR, wintypes.UINT, ctypes.c_int, ctypes.c_int,
                                  wintypes.UINT]
    user32.GetIconInfo.argtypes = [wintypes.HICON, ctypes.POINTER(IconInfo)]
    user32.DestroyIcon.argtypes = [wintypes.HICON]
    gdi32.GetObjectW.argtypes = [wintypes.HANDLE, ctypes.c_int, wintypes.LPVOID]
    gdi32.DeleteObject.argtypes = [wintypes.HANDLE]
    image_icon, load_from_file = 1, 0x10
    for size in make_icons.SIZES:
        handle = user32.LoadImageW(None, str(ico), image_icon, size, size, load_from_file)
        assert handle, f"{size} px: Windows error {ctypes.get_last_error()}"
        try:
            info = IconInfo()
            assert user32.GetIconInfo(handle, ctypes.byref(info)), size
            try:
                bitmap = Bitmap()
                assert gdi32.GetObjectW(info.hbmColor, ctypes.sizeof(bitmap), ctypes.byref(bitmap)), size
                assert (bitmap.bmWidth, bitmap.bmHeight, bitmap.bmBitsPixel) == (size, size, 32)
            finally:
                gdi32.DeleteObject(info.hbmColor)
                gdi32.DeleteObject(info.hbmMask)
        finally:
            user32.DestroyIcon(handle)

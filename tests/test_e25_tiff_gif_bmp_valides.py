"""Step 25: valid TIFF, GIF and BMP files still convert by « Images vers PDF ».

Check: the lot of the conversions made ``convert._image_page`` refuse an image when MuPDF
warns while decoding it (02/B13). The dialog of « Images vers PDF » offers BMP, GIF and TIFF
too (``_IMAGE_EXTENSIONS`` of ``app/window.py``); nobody had checked that a valid file of
these kinds raises no warning. PIL is not installed: the files are written byte by byte.

Expected: each valid file gives one page that shows its pixels (a red image, a blue square
in its top left corner).
"""

from __future__ import annotations

import struct
import zlib

import pymupdf
import pytest

from app.engine import convert, document

W, H = 8, 6
RED, BLUE = (220, 30, 30), (30, 30, 220)


def _pixel(x: int, y: int) -> tuple[int, int, int]:
    return BLUE if x < 2 and y < 2 else RED


def bmp() -> bytes:
    """A 24 bit BMP, rows bottom up in BGR, each padded to 4 bytes."""
    row_size = (W * 3 + 3) // 4 * 4
    rows = b""
    for y in reversed(range(H)):
        row = b"".join(bytes(reversed(_pixel(x, y))) for x in range(W))
        rows += row + b"\x00" * (row_size - len(row))
    info = struct.pack("<IiiHHIIiiII", 40, W, H, 1, 24, 0, len(rows), 2835, 2835, 0, 0)
    head = struct.pack("<2sIHHI", b"BM", 14 + len(info) + len(rows), 0, 0, 14 + len(info))
    return head + info + rows


def gif() -> bytes:
    """A GIF 87a with a two colour table; LZW codes of 3 bits, a clear code before each pixel."""
    clear, end = 4, 5
    codes = []
    for y in range(H):
        for x in range(W):
            codes += [clear, 1 if _pixel(x, y) == BLUE else 0]
    codes.append(end)
    bits = sum(c << (3 * i) for i, c in enumerate(codes))
    lzw = bits.to_bytes((3 * len(codes) + 7) // 8, "little")
    blocks = b"".join(bytes([len(lzw[i:i + 255])]) + lzw[i:i + 255]
                      for i in range(0, len(lzw), 255))
    return (b"GIF87a" + struct.pack("<HHBBB", W, H, 0x80, 0, 0) + bytes(RED) + bytes(BLUE)
            + b"\x2c" + struct.pack("<HHHHB", 0, 0, W, H, 0) + b"\x02" + blocks + b"\x00\x3b")


def tiff() -> bytes:
    """An uncompressed RGB TIFF, little endian, one strip."""
    pixels = b"".join(bytes(_pixel(x, y)) for y in range(H) for x in range(W))
    entries = [  # tag, type (3 short, 4 long), count, value
        (256, 3, 1, W), (257, 3, 1, H), (258, 3, 3, None), (259, 3, 1, 1), (262, 3, 1, 2),
        (273, 4, 1, None), (277, 3, 1, 3), (278, 3, 1, H), (279, 4, 1, len(pixels)),
        (284, 3, 1, 1),
    ]
    ifd_size = 2 + 12 * len(entries) + 4
    bits_at = 8 + ifd_size
    strip_at = bits_at + 6
    ifd = struct.pack("<H", len(entries))
    for tag, kind, count, value in entries:
        if tag == 258:
            value = bits_at
        elif tag == 273:
            value = strip_at
        packed = struct.pack("<H", value) + b"\x00\x00" if kind == 3 and count == 1 \
            else struct.pack("<I", value)
        ifd += struct.pack("<HHI", tag, kind, count) + packed
    ifd += struct.pack("<I", 0)
    return b"II*\x00" + struct.pack("<I", 8) + ifd + struct.pack("<HHH", 8, 8, 8) + pixels


def png() -> bytes:
    """The same image as PNG, the reference every kind must equal."""
    raw = b"".join(b"\x00" + b"".join(bytes(_pixel(x, y)) for x in range(W)) for y in range(H))

    def chunk(kind: bytes, body: bytes) -> bytes:
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))

    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


KINDS = {"bmp": bmp, "gif": gif, "tiff": tiff}


@pytest.mark.parametrize("kind", sorted(KINDS))
def test_a_valid_image_converts_to_a_page_of_its_pixels(kind):
    data = KINDS[kind]()
    # precondition: the hand written file is the image meant, read by MuPDF itself
    pix = pymupdf.Pixmap(data)
    if (pix.width, pix.height) != (W, H) or pix.pixel(0, 0)[:3] != BLUE or pix.pixel(7, 5)[:3] != RED:
        raise RuntimeError(f"the {kind} written by hand is not the image meant")

    info = convert.images_to_pdf([(data, f"image.{kind}")])
    assert info["page_count"] == 1
    with document.locked() as doc:
        page = doc[0]
        shown = page.get_pixmap(dpi=72 * 4, alpha=False)
    sx, sy = shown.width / W, shown.height / H
    top_left = shown.pixel(int(sx), int(sy))
    bottom_right = shown.pixel(int(sx * 6.5), int(sy * 4.5))
    assert max(abs(a - b) for a, b in zip(top_left, BLUE)) < 40, top_left
    assert max(abs(a - b) for a, b in zip(bottom_right, RED)) < 40, bottom_right


def test_the_three_kinds_and_a_png_convert_together():
    data = [(png(), "a.png")] + [(KINDS[k](), f"b.{k}") for k in sorted(KINDS)]
    assert convert.images_to_pdf(data)["page_count"] == 4

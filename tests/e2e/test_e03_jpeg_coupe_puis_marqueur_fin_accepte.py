"""Defect (B13 by another form): a JPEG whose scan is cut, then closed by an EOI marker, is accepted.

B13 refused a truncated image by reading the warnings of MuPDF. A JPEG whose
entropy coded data stops halfway and is followed by the end marker FFD9 (what a
cut file "repaired" by a tool looks like) raises no warning: MuPDF fills the
missing blocks in silence, and both /api/overlay/image-file and
/api/overlay/image-path answer 200 with an image id; the signature written would
be the incomplete image. Expected (recipe 11, property 5): refused by a coded
error (``not_image``), as the truncated PNG and the JPEG without end marker are.
"""

from __future__ import annotations

import httpx
import pymupdf
import pytest


class Precondition(Exception):
    """A step before the assertion failed: not the expected failure of the reported defect."""


def _require(ok: bool, what) -> None:
    if not ok:
        raise Precondition(what)


def _full_jpeg() -> bytes:
    """240 x 120: top half blue, bottom half yellow."""
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 240, 120), 0)
    pix.set_rect(pix.irect, (230, 220, 0))
    pix.set_rect(pymupdf.IRect(0, 0, 240, 60), (0, 0, 220))
    return pix.tobytes("jpeg")


def _cut_jpeg(full: bytes) -> bytes:
    """Cut in the middle of the FIRST scan (the DC scan of this progressive JPEG), then EOI.

    A progressive JPEG may legitimately stop after a complete scan; stopping inside
    the first one leaves the lower blocks without any data.
    """
    sos = full.find(b"\xff\xda")
    start = sos + 2 + int.from_bytes(full[sos + 2:sos + 4], "big")
    end = start
    while not (full[end] == 0xFF and full[end + 1] not in (0x00, 0xFF) and not 0xD0 <= full[end + 1] <= 0xD7):
        end += 1
    return full[:start + (end - start) // 2] + b"\xff\xd9"


def _bottom(data: bytes) -> tuple:
    return pymupdf.Pixmap(data).pixel(120, 110)


@pytest.mark.parametrize("route", ["image-file", "image-path"])
def test_jpeg_cut_then_closed_by_eoi_is_refused(server, tmp_path, route):
    full = _full_jpeg()
    cut = _cut_jpeg(full)
    # Precondition, read apart: the full image is yellow at the bottom, the cut one is not
    # (its lower blocks are missing), and the cut file still ends with the EOI marker.
    yellow = _bottom(full)
    _require(yellow[0] > 180 and yellow[2] < 60, yellow)
    _require(cut.endswith(b"\xff\xd9") and len(cut) < len(full), len(cut))
    _require(_bottom(cut) != yellow and abs(_bottom(cut)[0] - yellow[0]) > 60, _bottom(cut))

    with httpx.Client(base_url=server.url, headers=server.headers(), timeout=30) as client:
        if route == "image-file":
            r = client.post("/api/overlay/image-file", files={"file": ("cut.jpg", cut, "image/jpeg")})
        else:
            path = tmp_path / "cut.jpg"
            path.write_bytes(cut)
            r = client.post("/api/overlay/image-path", json={"path": str(path)})

    assert r.status_code == 400 and r.json().get("error") == "not_image", r.text[:200]

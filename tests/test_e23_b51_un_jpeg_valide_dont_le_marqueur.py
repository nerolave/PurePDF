"""Step 23, security pass of closing: a valid JPEG whose EOI marker is preceded by fill bytes is refused.

Defect: the check of B24 (``_probed_jpeg`` of ``app/engine/overlay.py``, a JPEG cut in its scan then
closed by FFD9) puts its probe bytes right before the last 0xFF of the run that opens the next marker.
A JPEG whose marker is preceded by fill bytes (``FF FF FF D9``, allowed by ITU T.81, B.1.1.2: "Any
marker may optionally be preceded by any number of fill bytes") then reads ``FF 0B``, an unknown
marker, and ``overlay.load_image`` refuses it ("a scan of the JPEG stops before its end"), although
MuPDF decodes it to the very pixels of the same JPEG without fill bytes. Such an image was accepted
before step 23.

Expected: a JPEG that MuPDF decodes whole, to the pixels of its complete scan, is accepted by
``load_image`` (``/api/overlay/image-file``, ``/api/overlay/image-path``), fill bytes or not.
"""

from __future__ import annotations

import pymupdf
import pytest

from app.engine import overlay
from app.engine.document import DocumentError


class Precondition(Exception):
    """The forged JPEG is not what the test needs: no defect is claimed."""


def _jpeg() -> bytes:
    samples = bytes((i * 7 + (i // 192) * 13) % 256 for i in range(64 * 48 * 3))
    return pymupdf.Pixmap(pymupdf.csRGB, 64, 48, samples, False).tobytes("jpeg")


def test_a_jpeg_with_fill_bytes_before_its_end_marker_is_accepted():
    plain = _jpeg()
    if not plain.endswith(b"\xff\xd9"):
        raise Precondition("the JPEG written by MuPDF does not end with EOI")
    overlay.load_image(plain)  # the same image without fill bytes is accepted
    filled = plain[:-2] + b"\xff\xff\xff\xd9"
    # precondition, read apart: MuPDF decodes the filled JPEG to the same pixels
    try:
        same = pymupdf.Pixmap(filled).digest == pymupdf.Pixmap(plain).digest
    except Exception as exc:  # noqa: BLE001
        raise Precondition(f"MuPDF cannot decode the filled JPEG: {exc}") from None
    if not same:
        raise Precondition("MuPDF decodes the filled JPEG to other pixels")

    try:
        reply = overlay.load_image(filled)
    except DocumentError as exc:
        pytest.fail(f"a valid JPEG with fill bytes before EOI is refused: {exc.code}: {exc.detail}")
    assert (reply["width"], reply["height"]) == (64, 48)


def test_a_jpeg_cut_in_its_scan_then_closed_by_fill_bytes_and_eoi_stays_refused():
    """The other side of the rule (B24): fill bytes before EOI do not make a cut scan whole."""
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 240, 120), 0)
    pix.set_rect(pix.irect, (230, 220, 0))
    pix.set_rect(pymupdf.IRect(0, 0, 240, 60), (0, 0, 220))
    full = pix.tobytes("jpeg")
    sos = full.find(b"\xff\xda")
    start = sos + 2 + int.from_bytes(full[sos + 2:sos + 4], "big")
    end = start
    while not (full[end] == 0xFF and full[end + 1] not in (0x00, 0xFF) and not 0xD0 <= full[end + 1] <= 0xD7):
        end += 1
    cut = full[:start + (end - start) // 2] + b"\xff\xff\xff\xd9"
    try:
        bottom = pymupdf.Pixmap(cut).pixel(120, 110)
    except Exception as exc:  # noqa: BLE001
        raise Precondition(f"MuPDF cannot decode the cut JPEG: {exc}") from None
    if abs(bottom[0] - 230) <= 60:
        raise Precondition(f"the cut JPEG still shows its yellow bottom: {bottom}")

    with pytest.raises(DocumentError) as err:
        overlay.load_image(cut)
    assert err.value.code == "not_image"

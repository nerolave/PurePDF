"""Step 33, B12 (recette, points 8 and 9): an image mask (stencil, ``/ImageMask true``) is
copied in negative.

A stencil has no colour of its own: its samples say where the page paints the current fill
colour. ``selection._pixmap`` gave the alpha of the mask as a grey image: the pixels the
page paints black came white, the others black (page ``0 0 0 0 255 ...``, copy
``255 255 255 255 0 ...``), and a red or blue fill was lost. Fax pages scanned in CCITT are
often stencils.

Category (as B07): the copied image looks as the page draws it. Each kind of image whose
copy may differ from the page is a case here, compared pixel by pixel with the page rendered
at one device pixel per image pixel (tolerance 40 per channel, the copy laid over white):
stencils (black, coloured, ``/Decode [1 0]``, CCITT group 3, inline), an ``SMask`` with
``/Matte`` (MuPDF un-blends the colours but gave them opaque), and the kinds found right that
stay guarded: ``/Decode`` inverted in grey, RGB and CMYK, indexed images, CMYK with and
without an ICC profile, 16 bits per component, an explicit ``/Mask`` and a colour key mask.

Expected: the pixels a stencil paints have the fill colour the page gives them (in RGB,
whatever its colour space), the others are transparent (the PNG keeps transparency, as for
any masked image of point 8, so that the copy pasted elsewhere does not bring a white
background); an ``SMask`` gives the alpha of the image, ``/Matte`` or not.

PyMuPDF writes no CCITT data: the CCITT stencil is coded here by hand in Modified Huffman
(``/K 0``), and the page must show its pattern before the copy is compared.
"""

from __future__ import annotations

import pymupdf
import pytest

from app.engine import document, selection

W, H = 16, 8
RECT = pymupdf.Rect(100, 100, 164, 132)  # 4 points per image pixel: zoom 0.25 is one to one
INK = "<</FunctionType 2 /Domain [0 1] /C0 [0 0 0 0] /C1 [0 1 1 0] /N 1>>"


def _ccitt() -> bytes:
    """Rows of 4 black, 4 white, 4 black, 4 white: white 0, black 4, white 4, black 4, white 4."""
    bits = ("00110101" + "011" + "1011" + "011" + "1011") * H
    bits += "0" * (-len(bits) % 8)
    return bytes(int(bits[i:i + 8], 2) for i in range(0, len(bits), 8))


def _image(doc, page, fill: str | None = None) -> int:
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, W, H), False)
    pix.set_rect(pix.irect, (10, 10, 10))
    page.insert_image(RECT, pixmap=pix)
    xref = page.get_images(full=True)[0][0]
    doc.xref_set_key(xref, "SMask", "null")
    if fill:
        contents = page.get_contents()[0]
        doc.update_stream(contents, fill.encode() + b"\n" + doc.xref_stream(contents))
    return xref


def _stencil(doc, page, fill=None, decode=None, ccitt=False):
    xref = _image(doc, page, fill)
    doc.xref_set_key(xref, "ColorSpace", "null")
    doc.xref_set_key(xref, "ImageMask", "true")
    doc.xref_set_key(xref, "BitsPerComponent", "1")
    if decode:
        doc.xref_set_key(xref, "Decode", decode)
    if ccitt:
        doc.update_stream(xref, _ccitt(), compress=False)
        doc.xref_set_key(xref, "Filter", "/CCITTFaxDecode")
        doc.xref_set_key(xref, "DecodeParms", f"<</K 0 /Columns {W} /Rows {H}>>")
    else:
        doc.update_stream(xref, bytes([0x0F, 0x0F]) * H)
    return xref


def _separation_fill(doc, page):
    xref = _stencil(doc, page)
    sep = doc.get_new_xref()
    doc.update_object(sep, f"[/Separation /Rouge /DeviceCMYK {INK}]")
    resources = doc.xref_get_key(page.xref, "Resources")
    target = int(resources[1].split()[0]) if resources[0] == "xref" else page.xref
    key = "ColorSpace" if resources[0] == "xref" else "Resources/ColorSpace"
    doc.xref_set_key(target, key, f"<</CS9 {sep} 0 R>>")
    contents = page.get_contents()[0]
    doc.update_stream(contents, b"/CS9 cs 1 scn\n" + doc.xref_stream(contents))
    return xref


def _inline_stencil(doc, page):
    # no image object at all: the image lives in the content stream (BI ... ID ... EI)
    page.insert_text((50, 50), " ")
    xref = page.get_contents()[0]
    y = page.rect.height - RECT.y1
    doc.update_stream(xref, doc.xref_stream(xref) + (
        f"\nq 0 0 1 rg {RECT.width:g} 0 0 {RECT.height:g} {RECT.x0:g} {y:g} cm "
        f"BI /W {W} /H {H} /IM true /BPC 1 ID ").encode() + bytes([0x0F, 0x0F]) * H + b" EI Q\n")


def _matte(matte):
    def build(doc, page):
        xref = _image(doc, page)
        # red over the matte at alpha 50 %: the sample is matte + 0.5 * (red - matte)
        sample = bytes([128, 0, 0]) if matte == 0 else bytes([128, 127, 127])
        doc.update_stream(xref, sample * W * H)
        mask = doc.get_new_xref()
        doc.update_object(mask, f"<</Type/XObject/Subtype/Image/Width {W}/Height {H}"
                                f"/ColorSpace/DeviceGray/BitsPerComponent 8/Matte [{matte} {matte} {matte}]>>")
        doc.update_stream(mask, bytes([128]) * W * H)
        doc.xref_set_key(xref, "SMask", f"{mask} 0 R")
    return build


def _set(colour_space=None, decode=None, bpc=None, samples=b"", mask=None):
    def build(doc, page):
        xref = _image(doc, page)
        if colour_space:
            doc.xref_set_key(xref, "ColorSpace", colour_space)
        if decode:
            doc.xref_set_key(xref, "Decode", decode)
        if bpc:
            doc.xref_set_key(xref, "BitsPerComponent", str(bpc))
        doc.update_stream(xref, samples)
        if mask == "explicit":
            m = doc.get_new_xref()
            doc.update_object(m, f"<</Type/XObject/Subtype/Image/Width {W}/Height {H}/ImageMask true"
                                 "/BitsPerComponent 1>>")
            doc.update_stream(m, bytes([0x0F, 0x0F]) * H)
            doc.xref_set_key(xref, "Mask", f"{m} 0 R")
        elif mask:
            doc.xref_set_key(xref, "Mask", mask)
    return build


def _icc_cmyk(doc, page):
    xref = _image(doc, page)
    icc = doc.get_new_xref()
    # no CMYK profile can be shipped in a test: a profile MuPDF cannot read falls back to its
    # /Alternate, as the page does
    doc.update_object(icc, "<</N 4/Alternate/DeviceCMYK>>")
    doc.update_stream(icc, b"not a profile")
    doc.xref_set_key(xref, "ColorSpace", f"[/ICCBased {icc} 0 R]")
    doc.update_stream(xref, bytes([0, 255, 255, 0]) * W * H)


GREY_RAMP = bytes(i * 16 for i in range(W)) * H
CASES = {
    # B12: stencils
    "stencil_black": lambda d, p: _stencil(d, p),
    "stencil_red": lambda d, p: _stencil(d, p, fill="1 0 0 rg"),
    "stencil_decode_inverted": lambda d, p: _stencil(d, p, decode="[1 0]"),
    "stencil_ccitt": lambda d, p: _stencil(d, p, ccitt=True),
    "stencil_ccitt_blue": lambda d, p: _stencil(d, p, fill="0 0 1 rg", ccitt=True),
    "stencil_separation_fill": _separation_fill,
    "stencil_inline": _inline_stencil,
    # B12: soft mask with a matte
    "smask_matte_black": _matte(0),
    "smask_matte_white": _matte(1),
    # found right, kept guarded
    "decode_grey": _set("/DeviceGray", "[1 0]", samples=GREY_RAMP),
    "decode_rgb": _set(decode="[1 0 0 1 0 1]", samples=bytes([200, 50, 50]) * W * H),
    "decode_cmyk": _set("/DeviceCMYK", "[1 0 1 0 1 0 1 0]", samples=bytes([255, 0, 255, 255]) * W * H),
    "indexed": _set("[/Indexed /DeviceRGB 1 <FF000000FF00>]", bpc=8, samples=bytes([0, 1]) * (W * H // 2)),
    "indexed_decode": _set("[/Indexed /DeviceRGB 1 <FF000000FF00>]", "[1 0]", 8, bytes([0, 1]) * (W * H // 2)),
    "cmyk": _set("/DeviceCMYK", samples=bytes([0, 255, 255, 0]) * W * H),
    "cmyk_icc_fallback": _icc_cmyk,
    "bpc16_rgb": _set(bpc=16, samples=bytes([0xC8, 0, 0x32, 0, 0x64, 0]) * W * H),
    "bpc16_grey": _set("/DeviceGray", bpc=16, samples=b"".join(bytes([i * 16, 0]) for i in range(W)) * H),
    "explicit_mask": _set(samples=bytes([200, 0, 0]) * W * H, mask="explicit"),
    "colour_key_mask": _set(samples=(bytes([200, 0, 0]) * 4 + bytes([0, 0, 200]) * 4) * 2 * H,
                            mask="[0 10 0 10 190 210]"),
}


def _pdf(build, rotation: int = 0) -> bytes:
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    build(doc, page)
    if rotation:
        page.set_rotation(rotation)
    data = doc.tobytes()
    doc.close()
    return data


def _over_white(pixel: tuple, alpha: int | None) -> tuple:
    """A pixel of the copy laid over white. A PNG read into a Pixmap has its colours
    premultiplied by the alpha (MuPDF keeps every pixmap so): over white is c + 255 - alpha."""
    if len(pixel) == 1:
        pixel = pixel * 3
    if alpha is None:
        return tuple(pixel)
    return tuple(min(255, c + 255 - alpha) for c in pixel)


def _copied(data: bytes, name: str) -> pymupdf.Pixmap:
    document.close()
    document.open_bytes(data, name=name + ".pdf")
    assert len(selection.layer(0)["images"]) == 1
    png, ext = selection.image(0, 1)
    assert ext == ".png"
    return pymupdf.Pixmap(png)


@pytest.mark.parametrize("kind", list(CASES))
def test_the_copied_image_looks_as_the_page_draws_it(kind):
    data = _pdf(CASES[kind])
    with pymupdf.open("pdf", data) as doc:
        bbox = pymupdf.Rect(doc[0].get_image_info()[0]["bbox"])
        assert bbox == RECT, bbox
        shown = doc[0].get_pixmap(matrix=pymupdf.Matrix(0.25, 0.25), clip=RECT, alpha=False)
        page = [[shown.pixel(x, y) for x in range(W)] for y in range(H)]
    # precondition: the page draws the image (a white page would match a blank copy)
    assert any(px != (255, 255, 255) for row in page for px in row), page
    if kind.startswith("stencil"):
        # and a stencil both paints and leaves the page as it is
        assert len({px for row in page for px in row}) >= 2, page
    copied = _copied(data, kind)
    assert (copied.width, copied.height) == (W, H)
    gaps = []
    for y in range(H):
        for x in range(W):
            px = copied.pixel(x, y)
            got = _over_white(px[:-1] if copied.alpha else px, px[-1] if copied.alpha else None)
            if max(abs(a - b) for a, b in zip(got, page[y][x])) > 40:
                gaps.append(((x, y), got, page[y][x]))
    assert not gaps, f"{kind}: {len(gaps)} pixels differ from the page, first {gaps[:4]}"
    if kind.startswith("stencil"):
        # the pixels the stencil leaves are transparent, not white
        assert copied.alpha
        left = [copied.pixel(x, y)[-1] for y in range(H) for x in range(W) if page[y][x] == (255, 255, 255)]
        assert left and max(left) == 0, left


@pytest.mark.parametrize("where", ["rotated_page", "form_xobject"])
def test_a_stencil_keeps_its_fill_colour_wherever_the_page_draws_it(where):
    """A red stencil on a page turned by 90 degrees, and in a form XObject scaled on another
    page: its painted pixels are red, the others transparent."""
    data = _pdf(CASES["stencil_red"], rotation=90 if where == "rotated_page" else 0)
    if where == "form_xobject":
        src = pymupdf.open("pdf", data)
        doc = pymupdf.open()
        doc.new_page(width=595, height=842).show_pdf_page(pymupdf.Rect(300, 300, 500, 500), src, 0,
                                                          clip=pymupdf.Rect(90, 90, 180, 140))
        data = doc.tobytes()
    copied = _copied(data, where)
    assert copied.alpha and (copied.width, copied.height) == (W, H)
    painted = {copied.pixel(x, 0) for x in range(4)}
    left = {copied.pixel(x, 0)[-1] for x in range(4, 8)}
    assert painted == {(255, 0, 0, 255)}, painted
    assert left == {0}, left

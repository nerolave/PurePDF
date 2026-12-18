"""Icons of the editor, size by size, and the three .ico files made from them.

    app/EditeurPDF.ico             the application (exe, shortcuts): the folded P on a black tile
    app/EditeurPDF-document.ico    a PDF file opened with the editor: a page, an orange « PDF »
                                   label, the tile of the application
    packaging/marque/installeur.ico   the installer: the tile on its drive

From 48 px, the tiles are the images of the kit (packaging/marque/*_1024.png), each pixel the
mean of those it covers. Under 48 px such an image blurs: each size is then drawn on its own pixel
grid (edges on whole pixels, letters dot by dot), so that 16 px is as sharp as 256 px. The page and
its label are drawn that way at every size. The drawings are SVG text; PyMuPDF, already the engine
of the editor, renders them, and each rendering goes into the .ico as a PNG image, as Windows
reads it.

Run from the root of the repository, after any change of a drawing:
    .venv\\Scripts\\python.exe packaging\\make_icons.py
    .venv\\Scripts\\python.exe packaging\\make_icons.py --preview <folder>   (one PNG per size too)
"""

from __future__ import annotations

import argparse
import functools
import math
import struct
import sys
from pathlib import Path

import cv2
import numpy as np
import pymupdf

sys.path.insert(0, str(Path(__file__).resolve().parent))
import make_brand  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
APP_ICO = ROOT / "app" / "EditeurPDF.ico"
DOCUMENT_ICO = ROOT / "app" / "EditeurPDF-document.ico"
SETUP_ICO = ROOT / "packaging" / "marque" / "installeur.ico"

# What Windows asks for at 100, 125, 150 and 200 %: lists and title bar (16), task bar (24),
# menus (32), desktop (48); then 128 and 256 for the large views.
SIZES = (16, 20, 24, 30, 32, 36, 40, 48, 60, 64, 72, 96, 128, 256)
FROM_THE_KIT = 48  # the first size the images of the kit are used at

ORANGE = "#ff5500"
TILE = "#17181b"
RIM = "#666a72"    # around the tile: it detaches it from a dark task bar
PAPER = "#ffffff"
EDGE = "#7d858f"   # around the page: it detaches it from a white window
FLAP = "#cfd6df"
LINE = "#a9b3be"
DRIVE = "#8b94a1"
# Facets of the folded P.
TOP, RIGHT, RIGHT_LOW, BOTTOM = "#ff9420", "#ffa63a", "#ff6a00", "#dc4200"
STEM_DARK, STEM_LIGHT, STEM = "#c93a06", "#ff8a14", "#ff5500"


def _r(x: float) -> int:
    """Nearest whole number, a half going up (round() of Python sends it to the even one)."""
    return math.floor(x + 0.5)


def _n(x: float) -> str:
    return f"{x:.3f}".rstrip("0").rstrip(".")


def _path(d: str, fill: str, extra: str = "") -> str:
    return f'<path d="{d}" fill="{fill}"{extra}/>'


def _rect(x: float, y: float, w: float, h: float, fill: str, rx: float = 0) -> str:
    """A rectangle; with round corners it is a path of arcs, which MuPDF draws true (its own
    rendering of the rx of a <rect> flattens the corners)."""
    r = min(rx, w / 2, h / 2)
    if r <= 0:
        return f'<rect x="{_n(x)}" y="{_n(y)}" width="{_n(w)}" height="{_n(h)}" fill="{fill}"/>'
    arc = f"a{_n(r)} {_n(r)} 0 0 1 "
    return _path(f"M{_n(x + r)} {_n(y)}H{_n(x + w - r)}{arc}{_n(r)} {_n(r)}V{_n(y + h - r)}{arc}{_n(-r)} {_n(r)}"
                 f"H{_n(x + r)}{arc}{_n(-r)} {_n(-r)}V{_n(y + r)}{arc}{_n(r)} {_n(-r)}Z", fill)


def _polygon(points, fill: str, x: float = 0, y: float = 0) -> str:
    return _path("M" + "L".join(f"{_n(x + a)} {_n(y + b)}" for a, b in points) + "Z", fill)


def _svg(size: int, body: list[str]) -> str:
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" '
            f'viewBox="0 0 {size} {size}">\n  ' + "\n  ".join(body) + "\n</svg>\n")


# ---- the application: the folded P on a black tile -------------------------------------

def _folded_p(x: int, y: int, height: int, bar: int, stem: int) -> list[str]:
    """The P of the logo, `height` pixels high, its edges on whole pixels: `stem` and `bar` are
    the widths of its stem and of its bowl."""
    w, bowl = _r(0.745 * height), _r(0.74 * height)
    cut = max(1, _r(0.21 * height))        # the two cut corners of the bowl
    foot = max(1, _r(0.14 * height))       # the slant of the foot
    middle, fold = bowl / 2, _r(0.45 * height)
    body = [_polygon([(0, 0), (w - cut, 0), (w, cut), (w, bowl - cut), (w - cut, bowl), (stem, bowl),
                      (stem, height - foot), (0, height)], STEM, x, y)]
    for points, fill in (
            ([(0, 0), (w - cut, 0), (w - bar, bar), (stem, bar)], TOP),
            ([(w - cut, 0), (w, cut), (w, middle), (w - bar, middle), (w - bar, bar)], RIGHT),
            ([(w - bar, middle), (w, middle), (w, bowl - cut), (w - cut, bowl), (w - bar, bowl - bar)], RIGHT_LOW),
            ([(stem, bowl - bar), (w - bar, bowl - bar), (w - cut, bowl), (stem, bowl)], BOTTOM),
            ([(0, 0), (stem, bar), (0, fold)], STEM_DARK),
            ([(stem, bar), (stem, fold + stem / 2), (0, fold)], STEM_LIGHT)):
        body.append(_polygon(points, fill, x, y))
    body.append(_rect(x + stem, y + bar, w - bar - stem, bowl - 2 * bar, TILE))
    return body


def _feather(x: int, y: int, height: int, stroke: float) -> str:
    """The feather over the P, from its foot to the corner of its bowl: a leaf outlined in white."""
    k = height / 100
    points = " ".join(_n(v) for v in (x + 2 * k, y + 97 * k, x + 8 * k, y + 60 * k, x + 34 * k, y + 28 * k,
                                      x + 73 * k, y + 22 * k, x + 64 * k, y + 56 * k, x + 38 * k, y + 72 * k,
                                      x + 22 * k, y + 73 * k))
    p = points.split()
    return (f'<path d="M{p[0]} {p[1]}C{" ".join(p[2:8])}C{" ".join(p[8:14])}Z" fill="#2b2523" '
            f'stroke="#ffffff" stroke-width="{_n(stroke)}" stroke-linejoin="round"/>')


# Per size: the left and the top of the P, its height, the widths of its bowl and of its stem,
# and the stroke of the feather (0: none, it would not be read).
_APP = {
    16: (4, 2, 12, 2, 3, 0),
    20: (5, 3, 15, 3, 4, 0),
    24: (6, 3, 18, 3, 5, 0),
    30: (8, 4, 22, 4, 5, 1.2),
    32: (8, 4, 24, 4, 6, 1.3),
    36: (9, 5, 27, 5, 7, 1.4),
    40: (10, 5, 30, 5, 7, 1.6),
}


def _tile(x: int, y: int, side: int, rim: int = 1) -> list[str]:
    return [_rect(x, y, side, side, RIM, rx=0.22 * side),
            _rect(x + rim, y + rim, side - 2 * rim, side - 2 * rim, TILE, rx=0.22 * side - rim)]


def _app_small(size: int) -> str:
    x, y, height, bar, stem, stroke = _APP[size]
    body = _tile(0, 0, size) + _folded_p(x, y, height, bar, stem)
    if stroke:
        body.append(_feather(x, y, height, stroke))
    return _svg(size, body)


@functools.lru_cache(maxsize=None)
def _kit(name: str, full: bool = False) -> np.ndarray:
    """An image of the kit; with `full`, without the empty margin around its drawing."""
    image = make_brand.read(make_brand.SOURCES / name)
    if not full:
        return image
    rows, columns = np.nonzero(image[..., 3] > 127)
    side = max(int(np.ptp(rows)), int(np.ptp(columns))) + 1
    top = (int(rows.min()) + int(rows.max()) + 1 - side) // 2
    left = (int(columns.min()) + int(columns.max()) + 1 - side) // 2
    return image[top:top + side, left:left + side]


def _from_kit(name: str, size: int, full: bool = False) -> np.ndarray:
    """An image of the kit at `size` pixels; the mean softens the small ones, a light mask
    sharpens their strokes again (its opacity is left as it is)."""
    image = make_brand.shrink(_kit(name, full), size)
    if size < 128:
        colours = image[..., :3].astype(np.float32)
        colours += 0.7 * (colours - cv2.GaussianBlur(colours, (0, 0), 0.8))
        image[..., :3] = np.clip(colours + 0.5, 0, 255)
    return image


def app_icon(size: int) -> np.ndarray:
    """The icon of the application, BGRA, `size` pixels of side (one of SIZES)."""
    if size < FROM_THE_KIT:
        return render(_app_small(size), size)
    return _from_kit("logiciel_1024.png", size)


# ---- a PDF file: a page, its orange « PDF » label, the tile of the application ----------

# Per size, in pixels: stroke of the letters (w), their height (H), the widths of P, D and F, the
# gap between two letters (g), the padding of the label beside (ph) and above and below (pv) them,
# and the side of the tile (0: lines of text instead).
_DOC = {
    16: dict(w=1, H=5, wp=3, wd=3, wf=3, g=1, ph=1, pv=1, tile=0),
    20: dict(w=1, H=6, wp=4, wd=4, wf=3, g=1, ph=2, pv=1, tile=0),
    24: dict(w=1, H=7, wp=5, wd=5, wf=4, g=1, ph=2, pv=1, tile=10),
    30: dict(w=2, H=9, wp=6, wd=6, wf=5, g=1, ph=2, pv=1, tile=10),
    32: dict(w=2, H=9, wp=7, wd=7, wf=6, g=1, ph=2, pv=2, tile=10),
    36: dict(w=2, H=10, wp=7, wd=7, wf=6, g=2, ph=2, pv=2, tile=13),
    40: dict(w=2, H=11, wp=8, wd=8, wf=7, g=2, ph=3, pv=2, tile=15),
    48: dict(w=2, H=11, wp=8, wd=8, wf=7, g=2, ph=4, pv=3, tile=18),
    60: dict(w=3, H=13, wp=10, wd=10, wf=9, g=2, ph=5, pv=3, tile=26),
    64: dict(w=3, H=14, wp=11, wd=11, wf=10, g=2, ph=5, pv=3, tile=26),
    72: dict(w=3, H=15, wp=11, wd=12, wf=10, g=3, ph=6, pv=4, tile=29),
    96: dict(w=4, H=16, wp=12, wd=13, wf=11, g=3, ph=6, pv=5, tile=39),
    128: dict(w=5, H=21, wp=16, wd=17, wf=14, g=4, ph=8, pv=7, tile=51),
    256: dict(w=10, H=40, wp=31, wd=33, wf=27, g=7, ph=16, pv=13, tile=110),
}

# Letters one pixel thick are drawn dot by dot, by their height.
_DOTS = {
    5: {"P": ("##.", "#.#", "##.", "#..", "#.."),
        "D": ("##.", "#.#", "#.#", "#.#", "##."),
        "F": ("###", "#..", "##.", "#..", "#..")},
    6: {"P": ("###.", "#..#", "#..#", "###.", "#...", "#..."),
        "D": ("###.", "#..#", "#..#", "#..#", "#..#", "###."),
        "F": ("###", "#..", "##.", "#..", "#..", "#..")},
    7: {"P": ("####.", "#...#", "#...#", "####.", "#....", "#....", "#...."),
        "D": ("####.", "#...#", "#...#", "#...#", "#...#", "#...#", "####."),
        "F": ("####", "#...", "#...", "###.", "#...", "#...", "#...")},
}


def _dots(rows: tuple[str, ...], x: int, y: int, fill: str) -> list[str]:
    """One rectangle per run of dots of each row."""
    out = []
    for j, row in enumerate(rows):
        i = 0
        while i < len(row):
            if row[i] != "#":
                i += 1
                continue
            start = i
            while i < len(row) and row[i] == "#":
                i += 1
            out.append(_rect(x + start, y + j, i - start, 1, fill))
    return out


def _letters(x: int, y: int, p: dict, fill: str) -> list[str]:
    """P, D and F from the left edge `x` and the top `y`."""
    w, height = p["w"], p["H"]
    if w == 1:
        dots = _DOTS[height]
        out = _dots(dots["P"], x, y, fill)
        x += p["wp"] + p["g"]
        out += _dots(dots["D"], x, y, fill)
        x += p["wd"] + p["g"]
        return out + _dots(dots["F"], x, y, fill)

    half = w / 2
    top, foot = y + half, y + height
    middle = y + _r(0.64 * height) - half  # foot of the bowl of P, and the arm of F
    paths = []
    # P: the stem, then the bowl back to the stem.
    r = (middle - top) / 2
    stem = x + half
    paths.append(f"M{_n(stem)} {_n(foot)}V{_n(top)}H{_n(x + p['wp'] - half - r)}"
                 f"a{_n(r)} {_n(r)} 0 0 1 0 {_n(2 * r)}H{_n(stem)}")
    # D: a closed half circle.
    x += p["wp"] + p["g"]
    r = (height - w) / 2
    stem = x + half
    paths.append(f"M{_n(stem)} {_n(top)}H{_n(x + p['wd'] - half - r)}"
                 f"a{_n(r)} {_n(r)} 0 0 1 0 {_n(2 * r)}H{_n(stem)}Z")
    # F: the stem and two arms, the lower one shorter.
    x += p["wd"] + p["g"]
    stem = x + half
    arm = x + p["wf"]
    paths.append(f"M{_n(stem)} {_n(foot)}V{_n(top)}H{_n(arm)}"
                 f"M{_n(stem)} {_n(middle)}H{_n(arm - max(1, _r(0.16 * p['wf'])))}")
    return [f'<path d="{"".join(paths)}" fill="none" stroke="{fill}" stroke-width="{w}" '
            f'stroke-linecap="butt" stroke-linejoin="miter"/>']


def _page(size: int) -> tuple[list[str], tuple[int, int, int]]:
    """The page and its label; then the left, the top and the side of the tile to lay on it."""
    p = _DOC[size]
    k = size / 128
    label_w = 2 * p["ph"] + p["wp"] + p["wd"] + p["wf"] + 2 * p["g"]
    label_h = p["H"] + 2 * p["pv"]
    margin = 0 if size <= 40 else _r(3 * k)
    top, bottom = margin, size - margin
    out = 1 if size <= 24 else _r(6 * k)    # how far the label sticks out on the left
    page_w = max(_r(0.78 * (bottom - top)), label_w - out + 2)
    left = (size - page_w - out + 1) // 2 + out
    right = left + page_w
    edge = max(1, _r(1.5 * k))
    fold = _r((0.26 if size >= 96 else 0.19) * page_w)
    inner = (math.sqrt(2) - 1) * edge       # how far the folded edge moves inside its frame
    body = [_polygon([(left, top), (right - fold, top), (right, top + fold), (right, bottom), (left, bottom)], EDGE),
            _polygon([(left + edge, top + edge), (right - fold - inner, top + edge),
                      (right - edge, top + fold + inner), (right - edge, bottom - edge),
                      (left + edge, bottom - edge)], PAPER),
            _polygon([(right - fold, top), (right, top + fold), (right - fold, top + fold)], EDGE)]
    if fold - 3.5 * edge >= 1:
        body.append(_polygon([(right - fold + edge, top + 2.414 * edge), (right - 2.414 * edge, top + fold - edge),
                              (right - fold + edge, top + fold - edge)], FLAP))
    label_y = top + max(2, _r(0.09 * size))
    if size > 24 and left - out + label_w >= right - fold:
        label_y = max(label_y, top + fold + 1)  # a long label goes under the fold
    body.append(_rect(left - out, label_y, label_w, label_h, ORANGE, rx=0 if size < 30 else max(1.5, 5 * k)))
    body += _letters(left - out + p["ph"], label_y + p["pv"], p, PAPER)

    side, under = p["tile"], label_y + label_h
    centre = (left + right) / 2
    if not side:  # lines of text
        for i, line in enumerate(range(under + 2, bottom - edge - 1, 2)):
            body.append(_rect(left + 3, line, page_w - (6 if i % 2 == 0 else 8), 1, LINE))
        return body, (0, 0, 0)
    lines = size >= 96
    space = bottom - edge - under - (_r(17 * k) if lines else 0)
    if side > space:
        raise ValueError(f"{size} px: a tile of {side} pixels, {space} left for it")
    x, y = _r(centre - side / 2), under + _r((space - side) / 2)
    if lines:
        thick, start = max(1, _r(3.4 * k)), _r(centre - 0.33 * page_w)
        first = bottom - edge - _r(14 * k)
        for i, long in enumerate((0.66, 0.46)):
            body.append(_rect(start, first + i * _r(6.4 * k), _r(long * page_w), thick, LINE if i == 0 else FLAP,
                              rx=thick / 2 if thick > 2 else 0))
    return body, (x, y, side)


# The P on the tile of the page, under 48 px: left, top, height, bowl and stem (as _APP).
_DOC_P = {24: (3, 2, 7, 1, 2), 30: (3, 2, 7, 1, 2), 32: (3, 2, 7, 1, 2), 36: (4, 2, 9, 2, 2), 40: (4, 2, 11, 2, 3)}


def document_icon(size: int) -> np.ndarray:
    """The icon of a PDF file, BGRA, `size` pixels of side (one of SIZES)."""
    body, (x, y, side) = _page(size)
    if side and size < FROM_THE_KIT:
        px, py, height, bar, stem = _DOC_P[size]
        body += [_rect(x, y, side, side, TILE, rx=0.2 * side), *_folded_p(x + px, y + py, height, bar, stem)]
    image = render(_svg(size, body), size)
    if size >= FROM_THE_KIT:
        tile = make_brand.premultiplied(_from_kit("logiciel_1024.png", side))
        ground = make_brand.premultiplied(image)
        part = ground[y:y + side, x:x + side]
        part *= 1 - tile[..., 3:] / 255
        part += tile
        image = make_brand.straight(ground)
    return image


# ---- the installer: the tile on its drive -----------------------------------------------

# Under 48 px: the side of the tile, the P on it (as _DOC_P), the height of the drive.
_SETUP = {
    16: (12, (3, 2, 8, 2, 2), 4), 20: (15, (4, 2, 11, 2, 3), 5), 24: (18, (5, 3, 12, 2, 3), 6),
    30: (22, (6, 3, 16, 3, 4), 8), 32: (24, (6, 3, 18, 3, 5), 8), 36: (27, (7, 4, 19, 3, 5), 9),
    40: (30, (8, 4, 22, 4, 5), 10),
}


def _arrow(x: int, foot: int, height: int) -> list[str]:
    """An arrow down, row by row: its point on the column `x`, the row over `foot`."""
    head = (height + 1) // 2
    rows = [_rect(x - i, foot - 1 - i, 2 * i + 1, 1, ORANGE) for i in range(head)]
    half = max(0, (head - 1) // 2)
    return [*rows, _rect(x - half, foot - height, 2 * half + 1, height - head, ORANGE)]


def setup_icon(size: int) -> np.ndarray:
    """The icon of the installer, BGRA, `size` pixels of side (one of SIZES)."""
    if size >= FROM_THE_KIT:
        return _from_kit("installeur_1024.png", size, full=True)
    side, (px, py, height, bar, stem), drive = _SETUP[size]
    x = (size - side) // 2
    body = [*_tile(x, 0, side), *_folded_p(x + px, py, height, bar, stem),
            _rect(0, size - drive, size, drive, DRIVE, rx=1 if size < 30 else 2),
            *_arrow(_r(0.8 * size), size - 1, drive + 2)]
    return render(_svg(size, body), size)


# ---- from the drawings to the files ----------------------------------------------------

def render(svg: str, size: int) -> np.ndarray:
    """An SVG drawn on a grid of `size` pixels, BGRA, transparent around the drawing."""
    with pymupdf.open(stream=svg.encode("utf-8"), filetype="svg") as doc:
        page = doc[0]
        zoom = pymupdf.Matrix(size / page.rect.width, size / page.rect.height)
        pixmap = page.get_pixmap(matrix=zoom, alpha=True)
        if (pixmap.width, pixmap.height) != (size, size):
            raise ValueError(f"{size} px asked, {pixmap.width} x {pixmap.height} rendered")
        return cv2.imdecode(np.frombuffer(pixmap.tobytes("png"), np.uint8), cv2.IMREAD_UNCHANGED)


def png(image: np.ndarray) -> bytes:
    return cv2.imencode(".png", image, [cv2.IMWRITE_PNG_COMPRESSION, 9])[1].tobytes()


def ico(images: dict[int, bytes]) -> bytes:
    """An .ico file from PNG images by size, the smallest first."""
    sizes = sorted(images)
    offset = 6 + 16 * len(sizes)
    entries, data = [], []
    for size in sizes:
        image = images[size]
        side = size if size < 256 else 0  # one byte each: 0 stands for 256
        entries.append(struct.pack("<BBBBHHII", side, side, 0, 0, 1, 32, len(image), offset))
        data.append(image)
        offset += len(image)
    return struct.pack("<HHH", 0, 1, len(sizes)) + b"".join(entries) + b"".join(data)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Write the icons of the editor from their drawings.")
    parser.add_argument("--preview", type=Path, help="folder that also receives one PNG per size")
    args = parser.parse_args(argv)
    for name, draw, path in (("app", app_icon, APP_ICO), ("document", document_icon, DOCUMENT_ICO),
                             ("setup", setup_icon, SETUP_ICO)):
        images = {size: png(draw(size)) for size in SIZES}
        path.write_bytes(ico(images))
        print(f"{path} ({len(images)} sizes, {path.stat().st_size} bytes)")
        if args.preview:
            args.preview.mkdir(parents=True, exist_ok=True)
            for size, image in images.items():
                (args.preview / f"{name}_{size}.png").write_bytes(image)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

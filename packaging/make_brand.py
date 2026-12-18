"""Images of the brand: the logo of PurePDF and the background of its start window (step 76).

    app/static/logo.png                 the folded P and its feather, 1080 px, transparent around
    app/static/demarrage.png            the background of the start window (app/demarrage.py)
    packaging/marque/assistant/*.png    the banner and the small logo of the installer, one per
                                        scale of the screen (packaging/EditeurPDF.iss)

The sources are in packaging/marque/, never shipped as they are. The P is cut out of the icon of
the kit (logiciel_1024.png), not of its « transparent » emblem of 2048 px: that one is the same
drawing enlarged, with a jagged, dark edge around the P and along the feather. The outline of the P
is made of straight lines, measured on that icon to a tenth of a pixel, so the mask is drawn from
the lines, not from the pixels; the feather is cut by the outer edge of its white stroke, and its
glow, where it leaves the P, is drawn again (white, transparent, so it suits any ground).

Run from the root of the repository, after any change of a source:
    .venv\\Scripts\\python.exe packaging\\make_brand.py
"""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
SOURCES = ROOT / "packaging" / "marque"
BRAND = ROOT / "app" / "static"
LOGO = BRAND / "logo.png"
BACKGROUND = BRAND / "demarrage.png"
WIZARD = SOURCES / "assistant"  # the images of the installer

LOGO_SIZE = 1080
WORK = 3  # the logo is cut at three times its size, then averaged down
# Corners of the P in logiciel_1024.png: where the lines fitted on its edges cross;
# the last one, under the round tip of the feather, is cut off.
OUTLINE = ((266.9, 176.9), (617.8, 176.9), (781.9, 324.9), (781.9, 532.5), (621.0, 687.5),
           (447.1, 687.5), (447.1, 772.1), (280.0, 861.8),
           (266.9, 852.0))
# The hole of the P, and beyond: under the feather, which covers its lower part.
HOLE = ((447.2, 288.1), (640.0, 403.4), (640.0, 640.0), (447.2, 640.0))
IN_THE_HOLE = (480, 400)
ON_THE_STROKE = (779, 328)
INSET = 1.0      # pixels of the source taken off the edge: they hold some of the dark ground
WHITE = 178      # the stroke of the feather: its darkest channel is over this, the glow is not
# The frame of the logo in the source: its top left corner, and the pixels of the logo for one.
FRAME, SCALE = (137.3, 136.1), 1.397
GLOW = (255, 250, 244)

SCALES = (100, 125, 150, 175, 200, 250, 300)  # of the screen, per cent
BANNER_SIZE, SMALL_SIZE = (164, 314), 58      # at 100 %, as Inno Setup shows them

BACKGROUND_SIZE = (2280, 1290)  # the start window (760 x 430) on a screen at 300 %


def read(path: Path, flags: int = cv2.IMREAD_UNCHANGED) -> np.ndarray:
    """An image file, whatever the characters of its path (cv2.imread wants ASCII ones)."""
    return cv2.imdecode(np.frombuffer(path.read_bytes(), np.uint8), flags)


def write(path: Path, image: np.ndarray, *options: int) -> None:
    ok, data = cv2.imencode(path.suffix, image, list(options))
    if not ok:
        raise ValueError(f"{path} could not be encoded")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data.tobytes())


def premultiplied(image: np.ndarray) -> np.ndarray:
    """BGRA floats whose colours are multiplied by their opacity: the form that is averaged."""
    out = image.astype(np.float32)
    out[..., :3] *= out[..., 3:] / 255
    return out


def straight(image: np.ndarray) -> np.ndarray:
    """The bytes of an image file from a premultiplied one."""
    out = image.copy()
    out[..., :3] *= 255 / np.maximum(out[..., 3:], 1e-3)
    out[out[..., 3] < 0.5] = 0
    return np.clip(out + 0.5, 0, 255).astype(np.uint8)


def shrink(image: np.ndarray, side: int) -> np.ndarray:
    """A square BGRA image made smaller by the mean of the pixels each new one covers."""
    return straight(cv2.resize(premultiplied(image), (side, side), interpolation=cv2.INTER_AREA))


def _polygon(points, side: int, scale: float) -> np.ndarray:
    xy = (np.array(points) - FRAME) * scale
    mask = np.zeros((side, side), np.uint8)
    cv2.fillPoly(mask, [np.round(xy * 256).astype(np.int32)], 255, shift=8)
    return mask


def _part_at(mask: np.ndarray, point, scale: float) -> np.ndarray:
    """The connected part of `mask` that holds `point` of the source."""
    x, y = np.round((np.array(point) - FRAME) * scale).astype(int)
    _, labels = cv2.connectedComponents(mask)
    if not labels[y, x]:
        raise ValueError(f"nothing at {point}")
    return np.where(labels == labels[y, x], 255, 0).astype(np.uint8)


def logo() -> np.ndarray:
    """The logo, BGRA, LOGO_SIZE pixels of side."""
    side, scale = LOGO_SIZE * WORK, SCALE * WORK
    place = np.array([[scale, 0, -FRAME[0] * scale], [0, scale, -FRAME[1] * scale]])
    source = read(SOURCES / "logiciel_1024.png")[..., :3]
    source = cv2.bilateralFilter(source, 5, 10, 2)  # the grain of its compression
    colours = cv2.warpAffine(source, place, (side, side), flags=cv2.INTER_LANCZOS4)

    def disc(radius: float) -> np.ndarray:
        return cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * round(radius * scale) + 1,) * 2)

    white = np.where(colours.min(axis=2) > WHITE, 255, 0).astype(np.uint8)
    white = _part_at(white, ON_THE_STROKE, scale)
    edges, _ = cv2.findContours(white, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    feather = cv2.drawContours(np.zeros_like(white), edges, -1, 255, cv2.FILLED)

    hole = _part_at(_polygon(HOLE, side, scale) & ~feather, IN_THE_HOLE, scale)
    solid = cv2.erode(_polygon(OUTLINE, side, scale) & ~hole, disc(INSET)) | feather

    # The colours of the edge come from the pixels just inside, free of the dark ground.
    inside = cv2.erode(solid, disc(1.2))
    _, nearest = cv2.distanceTransformWithLabels(255 - inside, cv2.DIST_L2, 5,
                                                 labelType=cv2.DIST_LABEL_PIXEL)
    palette = np.zeros((nearest.max() + 1, 3), np.uint8)
    palette[nearest[inside > 0]] = colours[inside > 0]
    colours = palette[nearest].astype(np.float32)
    colours += 0.6 * (colours - cv2.GaussianBlur(colours, (0, 0), 1.2 * scale))
    colours = np.clip(colours, 0, 255)

    glow = np.zeros((side, side), np.float32)
    for radius, weight in ((5, 0.35), (16, 0.75)):
        glow += weight * cv2.GaussianBlur(white.astype(np.float32), (0, 0), radius * scale)
    glow = np.clip(glow, 0, 255)[..., None]
    opaque = solid.astype(np.float32)[..., None] / 255
    out = np.empty((side, side, 4), np.float32)  # premultiplied: the P over the glow
    out[..., :3] = colours * opaque + np.float32(GLOW[::-1]) * glow / 255 * (1 - opaque)
    out[..., 3:] = 255 * opaque + glow * (1 - opaque)
    return straight(cv2.resize(out, (LOGO_SIZE, LOGO_SIZE), interpolation=cv2.INTER_AREA))


def background() -> np.ndarray:
    """The ground of the start window, BGR: the facets of the kit under an orange glow.

    Enlarged in floats, smoothed (the kit holds bands of one grey level), the glow of the mock-up
    added (a radial gradient), then a grain of one level: no eye sees it, and no band survives it, even
    once the image is shrunk to the scale of the screen."""
    width, height = BACKGROUND_SIZE
    k = width / 760
    ground = cv2.resize(read(SOURCES / "fond_1520.png")[..., :3].astype(np.float32), BACKGROUND_SIZE,
                        interpolation=cv2.INTER_CUBIC)
    smooth = np.clip(ground, 0, 255)
    for _ in range(2):
        smooth = cv2.bilateralFilter(smooth, 0, 5, 3 * k)
    # the circle of the mock-up: 600 px wide, 90 px out on the right and 70 px out at the top
    x, y = np.meshgrid((np.arange(width) + 0.5) / k, (np.arange(height) + 0.5) / k)
    far = np.hypot(x - (760 + 90 - 300), y - (-70 + 300)) / (300 * 2 ** 0.5)  # to the far corner
    alpha = np.interp(far, (0, 0.45, 0.68), (0.34, 0.09, 0)).astype(np.float32)
    alpha = cv2.GaussianBlur(alpha, (0, 0), 12 * k)[..., None]  # no visible ring at the stops
    out = smooth * (1 - alpha) + np.float32((0, 85, 255)) * alpha
    grain = np.random.default_rng(76).uniform(-1, 1, (height, width, 1)).astype(np.float32)
    return np.clip(out + grain + 0.5, 0, 255).astype(np.uint8)


def banner(drawn: np.ndarray) -> np.ndarray:
    """The banner of the installer, BGR: the one of the kit, whose logo has a jagged edge, with
    the logo `drawn` in its place."""
    image = read(SOURCES / "bandeau_656.png")[..., :3]
    left, top, right, bottom = 215, 98, 445, 392  # the old logo and its glow
    # its ground is a smooth gradient: filled from around, small, then enlarged
    small = cv2.resize(image, None, fx=1 / 8, fy=1 / 8, interpolation=cv2.INTER_AREA)
    hole = np.zeros(small.shape[:2], np.uint8)
    hole[top // 8:bottom // 8 + 1, left // 8:right // 8 + 1] = 255
    filled = cv2.GaussianBlur(cv2.inpaint(small, hole, 5, cv2.INPAINT_NS).astype(np.float32), (0, 0), 2)
    ground = cv2.resize(filled, image.shape[1::-1], interpolation=cv2.INTER_CUBIC)
    inside = np.zeros(image.shape[:2], np.float32)
    inside[top:bottom, left:right] = 1
    inside = cv2.GaussianBlur(inside, (0, 0), 4)[..., None]
    out = image * (1 - inside) + ground * inside
    side = round(LOGO_SIZE * (421 - 236) / (SCALE * (OUTLINE[2][0] - OUTLINE[0][0])))  # as wide as the old one
    logo_at = premultiplied(shrink(drawn, side))
    x = round(236 - (OUTLINE[0][0] - FRAME[0]) * SCALE * side / LOGO_SIZE)
    y = round(120 - (OUTLINE[0][1] - FRAME[1]) * SCALE * side / LOGO_SIZE)
    part = out[y:y + side, x:x + side]
    part *= 1 - logo_at[..., 3:] / 255
    part += logo_at[..., :3]
    return np.clip(out + 0.5, 0, 255).astype(np.uint8)


def main() -> int:
    drawn = logo()
    write(LOGO, drawn, cv2.IMWRITE_PNG_COMPRESSION, 9)
    write(BACKGROUND, background(), cv2.IMWRITE_PNG_COMPRESSION, 9)
    large = banner(drawn)
    for scale in SCALES:
        size = tuple(round(side * scale / 100) for side in BANNER_SIZE)
        write(WIZARD / f"bandeau-{scale}.png", cv2.resize(large, size, interpolation=cv2.INTER_AREA),
              cv2.IMWRITE_PNG_COMPRESSION, 9)
        write(WIZARD / f"logo-{scale}.png", shrink(drawn, round(SMALL_SIZE * scale / 100)),
              cv2.IMWRITE_PNG_COMPRESSION, 9)
    for path in (LOGO, BACKGROUND, *sorted(WIZARD.glob("*.png"))):
        print(path, path.stat().st_size)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

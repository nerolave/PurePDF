"""PDF files of the step 39 tests, and the reference: the engine code before the step.

Corpus of point 10 of the recipe (``CORPUS``, one builder per case, each a PDF of one page
unless said): text over images, text covered by an image drawn after it, an image with a
mask that lets its text show, the invisible layer of an OCR over a scan, a page that mixes
converted words and words left in the image (step 35), a turned page, a page without image,
and a page of at least 20 images and 1 500 letters (point 11, ``many_images``). Then the PDF
files of the human (``human_files``: ``echantillons/liens`` and ``echantillons/exemples-word`` of
the main repository, ignored by git; empty when they are absent). ``search_document`` is the
document of 20 pages of at least 20 images each of point 13.

The reference (``ref_inkless``, ``ref_scan_test``, ``ref_coverage``, ``ref_is_scanned``) is the
code of commit 1dab332 copied as it was (``ocr._inkless``, ``richtext._scan_test`` and
``_parts``, ``scanedit._coverage`` and ``is_scanned``): the oracle the new code must equal.
"""

from __future__ import annotations

import glob
from pathlib import Path

import pymupdf

from app.engine import ocr, scanedit, textedit

A4 = (595.0, 842.0)
WORDS = ("Lorem ipsum dolor sit amet consectetur adipiscing elit sed do eiusmod tempor "
         "incididunt ut labore et dolore magna aliqua Ut enim ad minim veniam quis").split()


# ---- the reference: code of commit 1dab332, copied as it was --------------------------

def ref_inkless(page: pymupdf.Page):
    _TEXT_ENTRIES, _IMAGE_ENTRIES = ocr._TEXT_ENTRIES, ocr._IMAGE_ENTRIES
    trace = page.get_texttrace()
    hidden = [pymupdf.Rect(s["bbox"]) for s in trace if s["type"] == 3 or s["opacity"] == 0]
    origins = [c[2] for s in trace for c in s["chars"]]
    log = page.get_bboxlog()
    masked = [pymupdf.Rect(i["bbox"]) for i in page.get_image_info() if i.get("has-mask")]

    def drawn(origin) -> bool:
        return any(abs(o[0] - origin[0]) <= 0.05 and abs(o[1] - origin[1]) <= 0.05 for o in origins)

    def see_through(r) -> bool:
        r = pymupdf.Rect(r)
        return any(abs(m.x0 - r.x0) < 1 and abs(m.y0 - r.y0) < 1 and abs(m.x1 - r.x1) < 1 and abs(m.y1 - r.y1) < 1
                   for m in masked)

    def covered(centre) -> bool:
        last_text = max((n for n, (kind, r) in enumerate(log)
                         if kind in _TEXT_ENTRIES and centre in pymupdf.Rect(r)), default=-1)
        return any(kind in _IMAGE_ENTRIES and centre in pymupdf.Rect(r) and not see_through(r)
                   for kind, r in log[last_text + 1:])

    def inkless(char, centre) -> bool:
        if char["c"].isspace():
            return False
        return (any(centre in h for h in hidden) or not drawn(char["origin"])
                or covered(centre))
    return inkless


def ref_scan_test(page: pymupdf.Page, inkless_of=ref_inkless):
    images = [pymupdf.Rect(i["bbox"]) for i in page.get_image_info()]
    if not images:
        return lambda lines: False
    inkless = inkless_of(page)

    def is_scan(lines: list) -> bool:
        for ln in lines:
            for c, _s in ln.chars:
                r = pymupdf.Rect(c["bbox"])
                centre = (r.tl + r.br) / 2
                if any(centre in im for im in images) and inkless(c, centre):
                    return True
        return False
    is_scan.parts = lambda lines: ref_parts(lines, images, inkless)
    return is_scan


def ref_parts(lines: list, images: list, inkless) -> tuple:
    left = own = 0
    for ln in lines:
        for c, _s in ln.chars:
            if c["c"].isspace():
                continue
            r = pymupdf.Rect(c["bbox"])
            centre = (r.tl + r.br) / 2
            if any(centre in im for im in images) and inkless(c, centre):
                left += 1
            else:
                own += 1
    return left, own


def ref_coverage(page: pymupdf.Page) -> float:
    _GRID = scanedit._GRID
    images = [pymupdf.Rect(i["bbox"]) for i in page.get_image_info()]
    if not images:
        return 0.0
    r = textedit.page_space(page).rect
    if r.is_empty:
        return 0.0
    hit = 0
    for i in range(_GRID):
        y = r.y0 + (i + 0.5) * r.height / _GRID
        for j in range(_GRID):
            p = pymupdf.Point(r.x0 + (j + 0.5) * r.width / _GRID, y)
            if any(p in im for im in images):
                hit += 1
    return hit / (_GRID * _GRID)


def ref_is_scanned(page: pymupdf.Page) -> bool:
    if ref_coverage(page) < scanedit.COVERAGE:
        return False
    visible, hidden = scanedit._letters(page)
    return visible == 0 or visible <= scanedit._VISIBLE_SHARE * hidden


# ---- builders ---------------------------------------------------------------------------

def _pixmap(colour: tuple, alpha: int | None = None, size: int = 8) -> pymupdf.Pixmap:
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, size, size), 1 if alpha is not None else 0)
    pix.set_rect(pix.irect, colour + ((alpha,) if alpha is not None else ()))
    return pix


def _image(page: pymupdf.Page, rect, colour=(200, 210, 230), alpha: int | None = None) -> None:
    page.insert_image(pymupdf.Rect(rect), pixmap=_pixmap(colour, alpha), keep_proportion=False)


def _line(n: int, length: int = 6) -> str:
    return " ".join(WORDS[(n + k) % len(WORDS)] for k in range(length))


def _done(doc: pymupdf.Document) -> bytes:
    data = doc.tobytes()
    doc.close()
    return data


def text_on_images() -> bytes:
    """Visible text written over images (a banner, a framed box): its own ink."""
    doc = pymupdf.open()
    page = doc.new_page(width=A4[0], height=A4[1])
    _image(page, (40, 60, 555, 200))
    _image(page, (300, 300, 555, 500), (240, 230, 200))
    for n in range(6):
        page.insert_text((50, 90 + 20 * n), _line(n), fontsize=12)
    for n in range(4):
        page.insert_text((60, 330 + 18 * n), _line(n + 3, 9), fontsize=11)  # half on the image
    page.insert_text((50, 700), "Plain text away from the images", fontsize=12)
    return _done(doc)


def text_under_image() -> bytes:
    """Text written first, then covered by an opaque image drawn after it."""
    doc = pymupdf.open()
    page = doc.new_page(width=A4[0], height=A4[1])
    for n in range(5):
        page.insert_text((50, 100 + 20 * n), _line(n), fontsize=12)
    _image(page, (40, 110, 400, 170))  # covers the middle lines
    page.insert_text((50, 300), "Text drawn after nothing", fontsize=12)
    _image(page, (40, 400, 300, 460))
    page.insert_text((50, 430), "Text drawn over that image", fontsize=12)
    return _done(doc)


def masked_image() -> bytes:
    """An image with a soft mask drawn over text lets the text show: it covers nothing."""
    doc = pymupdf.open()
    page = doc.new_page(width=A4[0], height=A4[1])
    for n in range(4):
        page.insert_text((50, 100 + 20 * n), _line(n), fontsize=12)
    _image(page, (40, 80, 400, 180), (250, 200, 120), alpha=90)
    page.insert_text((50, 300), _line(7), fontsize=12)
    _image(page, (40, 280, 400, 320), (120, 120, 120))  # opaque, after its text
    return _done(doc)


def ocr_layer() -> bytes:
    """A scan: one image over the page, an invisible layer (mode 3) and a clip layer (mode 7)."""
    doc = pymupdf.open()
    page = doc.new_page(width=A4[0], height=A4[1])
    _image(page, (0, 0) + A4, (245, 244, 240))
    for n in range(20):
        page.insert_text((50, 80 + 18 * n), _line(n, 8), fontsize=11, render_mode=3)
    for n in range(3):
        page.insert_text((50, 500 + 18 * n), _line(n, 5), fontsize=11, render_mode=7)
    return _done(doc)


def mixed_converted() -> bytes:
    """A page made editable (step 35): words written as text over the image of the scan, the
    words it could not read surely left in the image, invisible over it, some in the same line."""
    doc = pymupdf.open()
    page = doc.new_page(width=A4[0], height=A4[1])
    _image(page, (0, 0) + A4, (245, 244, 240))
    font = pymupdf.Font("helv")
    for n in range(12):
        y = 90 + 20 * n
        x = 50.0
        for k in range(6):
            word = WORDS[(n * 3 + k) % len(WORDS)]
            mode = 3 if (n + k) % 4 == 0 else 0
            page.insert_text((x, y), word, fontsize=12, render_mode=mode)
            x += font.text_length(word + " ", 12)
    for n in range(4):
        page.insert_text((50, 400 + 20 * n), _line(n + 5), fontsize=12, render_mode=3)
    for n in range(4):
        page.insert_text((50, 500 + 20 * n), _line(n + 9), fontsize=12)
    return _done(doc)


def turned_page() -> bytes:
    """Text on images and an invisible layer on a page turned by 90 degrees."""
    doc = pymupdf.open(stream=mixed_converted(), filetype="pdf")
    page = doc[0]
    _image(page, (300, 600, 550, 800), (180, 220, 180))
    page.insert_text((310, 650), _line(2, 4), fontsize=12)
    page.set_rotation(90)
    return _done(doc)


def no_image() -> bytes:
    doc = pymupdf.open()
    page = doc.new_page(width=A4[0], height=A4[1])
    for n in range(10):
        page.insert_text((50, 80 + 20 * n), _line(n), fontsize=12)
    page.insert_text((50, 400), _line(3), fontsize=12, render_mode=3)
    return _done(doc)


def _many_images_page(page: pymupdf.Page, lines: int = 44) -> None:
    """24 images over the page and ``lines`` lines of 7 to 8 words, visible, invisible or covered."""
    width, height = page.rect.width, page.rect.height
    cols, rows = 4, 6
    for i in range(rows):
        for j in range(cols):
            if (i + j) % 5 == 4:
                continue  # holes: some text lies on no image
            _image(page, (j * width / cols + 2, i * height / rows + 2,
                          (j + 1) * width / cols - 2, (i + 1) * height / rows - 2),
                   (200 + 10 * j, 190 + 8 * i, 220))
    for n in range(lines):
        y = 30 + n * (height - 50) / lines
        mode = 3 if n % 3 == 0 else 0
        page.insert_text((24, y), _line(n, 8), fontsize=10, render_mode=mode)
    # images drawn after some lines: they cover them
    for k in range(4):
        _image(page, (24, 30 + k * 160, 300, 50 + k * 160), (90, 90, 90))
    _image(page, (320, 100, 560, 160), (250, 200, 120), alpha=80)


def many_images() -> bytes:
    """One page of at least 20 images and 1 500 letters (point 11)."""
    doc = pymupdf.open()
    _many_images_page(doc.new_page(width=A4[0], height=A4[1]))
    return _done(doc)


CORPUS = {
    "text_on_images": text_on_images,
    "text_under_image": text_under_image,
    "masked_image": masked_image,
    "ocr_layer": ocr_layer,
    "mixed_converted": mixed_converted,
    "turned_page": turned_page,
    "no_image": no_image,
    "many_images": many_images,
}


def search_document(pages: int = 20) -> bytes:
    """``pages`` pages of 20 images each and some text (point 13); every fifth page a scan."""
    doc = pymupdf.open()
    for n in range(pages):
        page = doc.new_page(width=A4[0], height=A4[1])
        if n % 5 == 4:
            _image(page, (0, 0) + A4, (245, 244, 240))
            for k in range(10):
                page.insert_text((50, 80 + 18 * k), _line(k), fontsize=11, render_mode=3)
        for i in range(5):
            for j in range(4):
                _image(page, (40 + j * 130, 60 + i * 150, 140 + j * 130, 160 + i * 150),
                       (180 + 15 * j, 170 + 12 * i, 200))
        for k in range(8 if n % 5 != 4 else 0):
            page.insert_text((50, 700 + 14 * k), _line(n + k), fontsize=10)
    return _done(doc)


# ---- the files of the human -----------------------------------------------------------------

def _folder(name: str) -> Path | None:
    """``echantillons/<name>`` of the main repository (above the worktree), if there."""
    here = Path(__file__).resolve().parents[1]
    for folder in [here, *here.parents]:
        cand = folder / "echantillons" / name
        if cand.is_dir() and glob.glob(str(cand / "*.pdf")):
            return cand
    return None


def human_files() -> list:
    """Paths of the PDF files of ``echantillons/liens`` and ``echantillons/exemples-word``."""
    out = []
    for name in ("liens", "exemples-word"):
        folder = _folder(name)
        if folder:
            out.extend(sorted(glob.glob(str(folder / "*.pdf"))))
    return out

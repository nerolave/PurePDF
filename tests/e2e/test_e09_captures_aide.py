"""Helpers of the step 09 calibration tests (recipe points 14 and 15): no test in here.

* ``mockup_file()``: the mock-up B-principal.html, kept in the repository under
  docs/maquette-atelier/ of this copy, so that a fresh clone holds it.
* ``atelier_pdf()``: a six page PDF made by the test, close to the mock-up: page 1 holds
  a title and paragraphs, page 3 the fields of a form. No real PDF.
* ``guard_mockup(context)``: every request of the mock-up context that is not the local
  file is refused and recorded, so that a test can fail on it.
* PNG helpers on PyMuPDF (PIL is not in the .venv): crop, dominant colour, amplified
  absolute difference, two images side by side.
"""

from __future__ import annotations

from collections import Counter
from pathlib import Path

import pymupdf

COPY = Path(__file__).resolve().parents[2]
MOCKUP_REL = Path("docs/maquette-atelier/B-principal.html")


def mockup_file() -> Path:
    candidate = COPY / MOCKUP_REL
    if not candidate.is_file():
        raise AssertionError(f"{MOCKUP_REL} not found in {COPY}")
    return candidate


def mockup_url(state: str, theme: str) -> str:
    """The mock-up in the state `state` (its anchor) and theme ('clair' or 'sombre')."""
    return mockup_file().as_uri() + f"#{state}&theme={theme}"


# The accent « Ambre » of the light theme was darkened on 2026-12-22 for a contrast of 3:1 (it held 1.6 to
# 2:1): the one colour where the application leaves the mock-up on purpose. The file keeps what was drawn.
LIGHT_ACCENT_JS = """document.addEventListener('DOMContentLoaded', () => {
  const style = document.createElement('style');
  style.textContent = '.app[data-theme=clair]{--accent:#b47200;--accent-strong:#a36700}';
  document.head.appendChild(style);
});"""


def guard_mockup(context) -> list[str]:
    """Let through only the mock-up file itself; record and abort anything else."""
    context.add_init_script(LIGHT_ACCENT_JS)
    allowed = mockup_file().as_uri()
    refused: list[str] = []

    def handler(route):
        url = route.request.url
        if url.split("#")[0] == allowed:
            route.continue_()
        else:
            refused.append(url)
            route.abort()

    context.route("**/*", handler)
    return refused


def open_mockup(page, state: str, theme: str) -> None:
    """Load the mock-up afresh: its script reads the anchor once, at load."""
    page.goto("about:blank")
    page.goto(mockup_url(state, theme))
    page.wait_for_function("document.documentElement.dataset.ready === '1'")


PARAGRAPHS = [
    "Madame, Monsieur, nous avons le plaisir de vous adresser le dossier d'inscription pour "
    "l'année 2026 et 2027. Les cours reprennent le lundi 7 septembre.",
    "Le dossier complet se remet au secrétariat avant le 30 juin. Les places sont attribuées "
    "dans l'ordre d'arrivée des dossiers, puis selon le niveau de l'élève.",
    "Les tarifs tiennent compte du quotient familial. Un règlement en trois fois est possible "
    "sur demande, par chèque ou par virement.",
]


def atelier_pdf() -> bytes:
    """Six A4 pages: page 1 a title and paragraphs, page 3 a form, the others a line of text."""
    doc = pymupdf.open()
    for number in range(1, 7):
        page = doc.new_page(width=595, height=842)
        if number == 1:
            page.insert_text((60, 90), "Dossier d'inscription 2026", fontsize=22)
            y = 130
            for text in PARAGRAPHS:
                page.insert_textbox(pymupdf.Rect(60, y, 535, y + 90), text, fontsize=11)
                y += 90
        elif number == 3:
            page.insert_text((60, 70), "Bulletin d'inscription", fontsize=16)
            y = 100
            for name in ("Nom", "Prénom", "Date de naissance", "Téléphone", "Adresse", "Ville"):
                page.insert_text((60, y + 14), name, fontsize=10)
                widget = pymupdf.Widget()
                widget.field_type = pymupdf.PDF_WIDGET_TYPE_TEXT
                widget.field_name = name
                widget.rect = pymupdf.Rect(200, y, 520, y + 20)
                page.add_widget(widget)
                y += 34
            for name in ("Formation musicale", "Atelier d'ensemble"):
                page.insert_text((84, y + 12), name, fontsize=10)
                widget = pymupdf.Widget()
                widget.field_type = pymupdf.PDF_WIDGET_TYPE_CHECKBOX
                widget.field_name = name
                widget.rect = pymupdf.Rect(60, y, 74, y + 14)
                page.add_widget(widget)
                y += 28
        else:
            page.insert_text((60, 90), f"Page {number} du dossier", fontsize=14)
    data = doc.tobytes(garbage=3, deflate=True)
    doc.close()
    return data


# ---- PNG helpers ------------------------------------------------------------------------


def pixmap(png: bytes) -> pymupdf.Pixmap:
    pix = pymupdf.Pixmap(png)
    if pix.alpha:
        pix = pymupdf.Pixmap(pix, 0)
    return pix


def crop(pix: pymupdf.Pixmap, box: dict, scale: float) -> pymupdf.Pixmap:
    """The part of `pix` under the CSS box {x, y, width, height}, `scale` device pixels per px."""
    x0 = max(0, int(round(box["x"] * scale)))
    y0 = max(0, int(round(box["y"] * scale)))
    x1 = min(pix.width, int(round((box["x"] + box["width"]) * scale)))
    y1 = min(pix.height, int(round((box["y"] + box["height"]) * scale)))
    rect = pymupdf.IRect(x0, y0, max(x0 + 1, x1), max(y0 + 1, y1))
    out = pymupdf.Pixmap(pix.colorspace, rect, False)
    out.copy(pix, rect)
    out.set_origin(0, 0)
    return out


HOLE = (255, 0, 255)


def dominant(pix: pymupdf.Pixmap, holes=(), scale: float = 1.0) -> tuple[int, int, int]:
    """The most frequent colour of the image (exact RGB triple), the CSS boxes `holes`
    ({x, y, width, height}, relative to the image) left out: the miniatures of the pages
    are content of the PDF, not of the interface."""
    if holes:
        pix = pymupdf.Pixmap(pix, 0) if pix.alpha else pymupdf.Pixmap(pix)
        for box in holes:
            pix.set_rect(pymupdf.IRect(int(box["x"] * scale), int(box["y"] * scale),
                                       int((box["x"] + box["width"]) * scale) + 1,
                                       int((box["y"] + box["height"]) * scale) + 1),
                         HOLE + (255,) * (pix.n - 3))
    data = pix.samples
    n = pix.n
    counts = Counter(data[i:i + 3] for i in range(0, len(data), n))
    counts.pop(bytes(HOLE), None)
    return tuple(counts.most_common(1)[0][0])


def diff(a: pymupdf.Pixmap, b: pymupdf.Pixmap, gain: int = 4) -> pymupdf.Pixmap:
    """|a - b| per component, multiplied by `gain`, on the common size of the two."""
    w, h = min(a.width, b.width), min(a.height, b.height)
    rect = pymupdf.IRect(0, 0, w, h)
    ca = pymupdf.Pixmap(a.colorspace, rect, False)
    ca.copy(a, rect)
    cb = pymupdf.Pixmap(b.colorspace, rect, False)
    cb.copy(b, rect)
    table = bytes(min(255, d * gain) for d in range(256))
    sa, sb = ca.samples, cb.samples
    raw = bytes(abs(x - y) for x, y in zip(sa, sb)).translate(table)
    return pymupdf.Pixmap(pymupdf.csRGB, w, h, raw, False)


def side_by_side(a: pymupdf.Pixmap, b: pymupdf.Pixmap, gap: int = 8) -> pymupdf.Pixmap:
    w, h = a.width + gap + b.width, max(a.height, b.height)
    out = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, w, h), False)
    out.clear_with(128)
    a.set_origin(0, 0)
    out.copy(a, a.irect)
    b.set_origin(a.width + gap, 0)
    out.copy(b, b.irect)
    b.set_origin(0, 0)
    return out


def close_enough(c1, c2, tolerance: int = 3) -> bool:
    return all(abs(x - y) <= tolerance for x, y in zip(c1, c2))

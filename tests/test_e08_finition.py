"""Step 08 engine: drawn and typed signatures (recette 08, points 11 to 14).

Each write goes through the routes of app/routes/overlay.py called as functions
(check under the lock, then document.apply), the file is written by
document.save (before_save hook of step 03: subset) and read back by pymupdf.
Without the code of step 08 (routes signature-fonts, signature-text,
signature-drawing and their checks) every test here fails: it is the negative
control of the proof.
"""

from __future__ import annotations

import base64
import math
import shutil

import pymupdf
import pytest

from app.engine import document, overlay
from app.engine.document import DocumentError
from app.routes import overlay as routes
from fixtures import e03_pdfs

RED = "#c81e1e"
BLUE = "#1e3cc8"


def _handwriting() -> dict:
    fonts = routes.signature_fonts()["fonts"]
    if not fonts:
        pytest.skip("no handwriting font of the list is installed")
    return fonts[0]


def _drawing(color=(30, 60, 200), size=(120, 50)) -> str:
    """A PNG with a transparent background and one thick stroke, as the page sends it."""
    w, h = size
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, w, h), 1)
    pix.set_rect(pix.irect, (255, 255, 255, 0))  # transparent
    for x in range(5, w - 5):
        for y in range(h // 2 - 4, h // 2 + 4):
            pix.set_pixel(x, y, (*color, 255))
    return "data:image/png;base64," + base64.b64encode(pix.tobytes("png")).decode("ascii")


def _open():
    document.open_bytes(e03_pdfs.pages_pdf(), name="e08.pdf", discard=True)


def _unchanged(revision):
    info = document.info()
    assert info["revision"] == revision and info["can_undo"] is False and info["modified"] is False


def _saved(tmp_path, name="out.pdf") -> pymupdf.Document:
    target = tmp_path / name
    document.save(str(target))
    return pymupdf.open(target)


# ---- handwriting fonts -------------------------------------------------------------

def test_handwriting_fonts_are_the_known_families_whose_file_exists():
    fonts = overlay.handwriting_fonts()
    families = [f["family"] for f in fonts]
    known = [f.lower() for f in overlay.HANDWRITING_FAMILIES]
    assert all(f.lower() in known for f in families)
    assert len(set(families)) == len(families)  # one face per family
    for font in fonts:
        assert font["file"].lower().startswith(overlay.windows_font_dir().lower())
    listed = routes.signature_fonts()["fonts"]
    assert [f["id"] for f in listed] == [f["id"] for f in fonts]
    assert all("file" not in f for f in listed)


def test_a_family_whose_file_is_missing_is_not_offered(tmp_path, monkeypatch):
    real = overlay.handwriting_fonts()
    if len(real) < 2:
        pytest.skip("two handwriting fonts are needed")
    folder = tmp_path / "Fonts"
    folder.mkdir()
    kept = real[0]
    shutil.copy(kept["file"], folder)
    shutil.copy(overlay.font_by_id("win:arial.ttf")["file"] if any(
        f["id"] == "win:arial.ttf" for f in overlay.list_fonts()) else kept["file"], folder)
    monkeypatch.setattr(overlay, "windows_font_dir", lambda: str(folder))
    monkeypatch.setattr(overlay, "_fonts_cache", None)
    try:
        offered = overlay.handwriting_fonts()
        assert [f["family"] for f in offered] == [kept["family"]]
    finally:
        monkeypatch.setattr(overlay, "_fonts_cache", None)


# ---- typed name ----------------------------------------------------------------------

def test_typed_name_is_vector_text_in_its_font_and_color(tmp_path):
    font = _handwriting()
    _open()
    routes.add_signature_text({"page": 1, "x": 100, "y": 300, "text": "Jean Dupont",
                               "font": font["id"], "size": 24, "color": BLUE})
    info = document.info()
    assert info["undo_label"] == "Ajout d'une signature tapée"
    doc = _saved(tmp_path)
    page = doc[1]
    assert "Jean Dupont" in page.get_text()
    spans = [s for b in page.get_text("dict")["blocks"] for line in b.get("lines", [])
             for s in line["spans"] if "Jean" in s["text"]]
    assert spans, "the name is not read back as text"
    span = spans[0]
    family = font["family"].replace(" ", "").lower()  # base font names drop the spaces or not
    assert span["font"].split("+")[-1].replace("-", "").replace(" ", "").lower().startswith(family), span["font"]
    assert span["color"] == int(BLUE[1:], 16)
    embedded = [f for f in page.get_fonts() if f[4].startswith(overlay.FONT_PREFIX)]
    assert embedded and "+" in embedded[0][3]  # embedded, as a subset


def test_typed_name_undo_redo_and_read_back_after_reopening(tmp_path):
    font = _handwriting()
    _open()
    routes.add_signature_text({"page": 0, "x": 80, "y": 500, "text": "Marie Curie",
                               "font": font["id"], "size": 30, "color": RED})
    with document.locked() as doc:
        assert "Marie Curie" in doc[0].get_text()
    document.undo()
    with document.locked() as doc:
        assert "Marie Curie" not in doc[0].get_text()
    document.redo()
    first = _saved(tmp_path, "a.pdf")
    assert "Marie Curie" in first[0].get_text()
    document.open_path(str(tmp_path / "a.pdf"))
    with document.locked() as doc:
        assert "Marie Curie" in doc[0].get_text()


def test_character_missing_from_the_font_is_refused():
    font = _handwriting()
    _open()
    before = document.info()["revision"]
    with pytest.raises(DocumentError) as err:
        routes.add_signature_text({"page": 0, "x": 80, "y": 500, "text": "Nom \u4e2d\u6587",
                                   "font": font["id"], "size": 24, "color": RED})
    assert err.value.code == "unsupported_chars"
    _unchanged(before)


# ---- drawn signature ---------------------------------------------------------------------

def test_drawing_is_an_image_with_smask_in_its_rectangle(tmp_path):
    source = e03_pdfs.pages_pdf()
    _open()
    rect = pymupdf.Rect(60, 620, 240, 695)
    background = pymupdf.open(stream=source, filetype="pdf")[0].get_pixmap(alpha=False)
    routes.add_signature_drawing({"page": 0, "rect": list(rect), "png": _drawing()})
    assert document.info()["undo_label"] == "Ajout d'une signature dessinée"
    page = _saved(tmp_path)[0]
    info = page.get_images(full=True)[0]
    assert info[1] != 0  # smask
    found = page.get_image_rects(info[0])[0]
    assert abs(found.x0 - rect.x0) < 0.5 and abs(found.y1 - rect.y1) < 0.5
    pix = page.get_pixmap(alpha=False)
    corner = (int(rect.x0 + 2), int(rect.y0 + 2))  # outside the stroke
    assert pix.pixel(*corner) == background.pixel(*corner)
    stroke = pix.pixel(int((rect.x0 + rect.x1) / 2), int((rect.y0 + rect.y1) / 2))
    assert abs(stroke[0] - 30) < 25 and abs(stroke[1] - 60) < 25 and abs(stroke[2] - 200) < 25, stroke


def test_drawing_undo_redo_and_read_back_after_reopening(tmp_path):
    _open()
    rect = [100, 100, 220, 150]
    routes.add_signature_drawing({"page": 2, "rect": rect, "png": _drawing()})
    document.undo()
    with document.locked() as doc:
        assert not doc[2].get_images()
    document.redo()
    _saved(tmp_path, "b.pdf")
    document.open_path(str(tmp_path / "b.pdf"))
    with document.locked() as doc:
        images = doc[2].get_images(full=True)
        assert images and images[0][1] != 0


# ---- refusals (point 14): every kind of input for every new field --------------------

KINDS = {
    "string": "abc",
    "huge_int": 10 ** 400,
    "non_finite": math.inf,
    "nan": math.nan,
    "list": [1, 2],
    "object": {"a": 1},
    "absent": None,
}


def _valid_text(font):
    return {"page": 0, "x": 80, "y": 500, "text": "Nom", "font": font, "size": 24, "color": RED}


def _valid_drawing():
    return {"page": 0, "rect": [60, 620, 240, 695], "png": _drawing()}


def _refused(call, body):
    before = document.info()["revision"]
    with pytest.raises(DocumentError) as err:
        call(body)
    assert err.value.status < 500
    _unchanged(before)
    return err.value.code


@pytest.mark.parametrize("field", ["page", "x", "y", "text", "font", "size", "color"])
@pytest.mark.parametrize("kind", list(KINDS))
def test_typed_signature_refuses_each_kind_of_bad_input(field, kind):
    font = _handwriting()
    _open()
    body = _valid_text(font["id"])
    if kind == "absent":
        body.pop(field)
    else:
        body[field] = KINDS[kind]
    if field in ("text",) and kind == "string":
        pytest.skip("a string is the valid kind of the name")
    if field == "font" and kind == "string":
        body[field] = "win:arial.ttf"  # a font, but not a handwriting font of the list
    if field == "color" and kind == "string":
        body[field] = "rouge"
    _refused(routes.add_signature_text, body)


@pytest.mark.parametrize("field", ["page", "rect", "png"])
@pytest.mark.parametrize("kind", list(KINDS))
def test_drawn_signature_refuses_each_kind_of_bad_input(field, kind):
    _open()
    body = _valid_drawing()
    if kind == "absent":
        body.pop(field)
    else:
        body[field] = KINDS[kind]
    _refused(routes.add_signature_drawing, body)


@pytest.mark.parametrize("rect", [[10 ** 400, 0, 1, 1], [0, 0, math.inf, 10], [0, 0, 1e300, 1e300],
                                  [-500, -500, -400, -400], [0, 0, 0, 0], [1, 2, 3], ["a", 0, 1, 1]])
def test_drawn_rectangle_refused(rect):
    _open()
    _refused(routes.add_signature_drawing, {**_valid_drawing(), "rect": rect})


def test_drawn_image_other_than_png_or_too_large_or_opaque_is_refused():
    _open()
    jpeg = "data:image/jpeg;base64," + base64.b64encode(e03_pdfs.jpeg_image()).decode()
    jpeg_as_png = "data:image/png;base64," + base64.b64encode(e03_pdfs.jpeg_image()).decode()
    assert _refused(routes.add_signature_drawing, {**_valid_drawing(), "png": jpeg}) == "not_png"
    assert _refused(routes.add_signature_drawing, {**_valid_drawing(), "png": jpeg_as_png}) == "not_png"
    assert _refused(routes.add_signature_drawing,
                    {**_valid_drawing(), "png": "data:image/png;base64,@@@"}) == "not_png"
    big = "data:image/png;base64," + "A" * (overlay.MAX_DRAWING_BYTES * 2)
    assert _refused(routes.add_signature_drawing, {**_valid_drawing(), "png": big}) == "image_too_large"
    opaque = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 20, 20), 0)
    opaque.clear_with(255)
    png = "data:image/png;base64," + base64.b64encode(opaque.tobytes("png")).decode()
    assert _refused(routes.add_signature_drawing, {**_valid_drawing(), "png": png}) == "not_transparent"
    fake = "data:image/png;base64," + base64.b64encode(e03_pdfs.fake_png()).decode()
    assert _refused(routes.add_signature_drawing, {**_valid_drawing(), "png": fake}) == "not_image"


def test_typed_name_empty_too_long_multiline_or_outside_page_is_refused():
    font = _handwriting()
    _open()
    body = _valid_text(font["id"])
    assert _refused(routes.add_signature_text, {**body, "text": "   "}) == "empty_name"
    assert _refused(routes.add_signature_text,
                    {**body, "text": "x" * (overlay.MAX_NAME + 1)}) == "name_too_long"
    assert _refused(routes.add_signature_text, {**body, "text": "a\nb"}) == "invalid_input"
    assert _refused(routes.add_signature_text, {**body, "x": 5000}) == "out_of_page"
    assert _refused(routes.add_signature_text, {**body, "size": 1000}) == "size_out_of_range"
    assert _refused(routes.add_signature_text, {**body, "font": "helv"}) == "unknown_font"
    assert _refused(routes.add_signature_text, {**body, "font": "C:\\Windows\\Fonts\\arial.ttf"}) == "unknown_font"


def test_body_that_is_not_an_object_is_refused():
    _open()
    for body in (None, [1], "x", 3):
        _refused(routes.add_signature_text, body)
        _refused(routes.add_signature_drawing, body)

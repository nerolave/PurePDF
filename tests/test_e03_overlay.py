"""Step 03 engine: text, signature image and AcroForm, proved on the file written by save.

Recette 03, points 4 to 7, 9, 10, 13 to 15 and 17. Each test opens a PDF built by
tests/fixtures/e03_pdfs.py, writes through document.apply exactly as the routes
do (check under the lock, then apply), saves with document.save (so the
before_save hook of overlay.py runs) and reads the written file back with
pymupdf.open.
"""

from __future__ import annotations

import pymupdf
import pytest

from app.engine import document, overlay
from app.engine.document import DocumentError
from fixtures import e03_pdfs

ARIAL = "win:arial.ttf"
SHOWN = pymupdf.Point(110, 160)  # top left corner of the block, as displayed


def _open(data: bytes, name: str = "e03.pdf") -> None:
    document.open_bytes(data, name=name)


def _add_text(page, x, y, text, font="helv", size=18, color="#c81e1e"):
    with document.locked() as doc:
        args = overlay.check_text(doc, page, x, y, text, font, size, color)
        document.apply("add_text", lambda d: overlay.insert_text(d, **args), label="Ajout de texte")


def _add_image(page, rect, data):
    held = overlay.load_image(data)
    with document.locked() as doc:
        args = overlay.check_image(doc, page, list(rect), held["id"])
        document.apply("add_image", lambda d: overlay.insert_image(d, **args),
                       label="Ajout d'une signature")


def _set(page, xref, value):
    with document.locked() as doc:
        args = overlay.check_field(doc, page, xref, value)
        document.apply("set_field", lambda d: overlay.set_field(d, **args),
                       label="Remplissage d'un champ")


def _saved(tmp_path, name="out.pdf") -> pymupdf.Document:
    target = tmp_path / name
    document.save(str(target))
    return pymupdf.open(target)


def _unrotated(page_no: int, shown: pymupdf.Point) -> pymupdf.Point:
    with document.locked() as doc:
        return shown * doc[page_no].derotation_matrix


def _need_arial():
    if not any(f["id"] == ARIAL for f in overlay.list_fonts()):
        pytest.skip("Arial is not installed")


def _unchanged():
    info = document.info()
    assert info["modified"] is False and info["can_undo"] is False


# ---- fonts ----------------------------------------------------------------------

def test_font_list_has_standard_and_windows_fonts():
    fonts = overlay.list_fonts()
    names = [f["name"] for f in fonts]
    assert names[:3] == ["Helvetica", "Times", "Courier"]
    ids = [f["id"] for f in fonts]
    assert len(ids) == len(set(ids)) and len(names) == len(set(names))
    windows = [f for f in fonts if not f["standard"]]
    assert all(f["file"].lower().endswith((".ttf", ".otf")) for f in windows)
    arial = [f for f in windows if f["id"] == ARIAL]
    if arial:
        assert arial[0]["name"] == "Arial Regular" and arial[0]["family"] == "Arial"


def test_unknown_font_or_path_is_refused():
    _open(e03_pdfs.pages_pdf(embed_font=False))
    for font in ("arial", r"C:\Windows\Fonts\arial.ttf", "win:..\\..\\x.ttf", None, 3):
        with pytest.raises(DocumentError) as err:
            _add_text(0, 100, 100, "x", font=font)
        assert err.value.code == "unknown_font"
    _unchanged()


# ---- points 4 and 5: position, font, size, color, straight on rotated pages ------

@pytest.mark.parametrize("font", ["helv", "tiro", "cour", ARIAL])
def test_text_read_back_at_its_place_on_straight_and_rotated_pages(tmp_path, font):
    if font == ARIAL:
        _need_arial()
    _open(e03_pdfs.pages_pdf())
    points = {}
    for page_no in range(3):
        point = _unrotated(page_no, SHOWN)
        points[page_no] = point
        _add_text(page_no, point.x, point.y, f"Bonjour p{page_no}\nSeconde ligne", font=font,
                  size=18, color="#c81e1e")
    doc = _saved(tmp_path)
    expected_font = {"helv": "Helvetica", "tiro": "Times", "cour": "Courier", ARIAL: "Arial"}[font]
    for page_no in range(3):
        page = doc[page_no]
        assert page.rotation == (0, 90, 270)[page_no]
        words = [w for w in page.get_text("words") if not w[4].startswith(("Texte", "d'origine"))]
        texts = [w[4] for w in words]
        for word in (f"Bonjour", f"p{page_no}", "Seconde", "ligne"):
            assert word in texts, (page_no, texts)
        first = next(w for w in words if w[4] == "Bonjour")
        corner = pymupdf.Rect(first[:4]) * page.rotation_matrix
        assert abs(corner.x0 - SHOWN.x) <= 2 and abs(corner.y0 - SHOWN.y) <= 2, (page_no, corner)
        # The same corner given in points of the unrotated page.
        back = pymupdf.Point(corner.x0, corner.y0) * page.derotation_matrix
        assert abs(back.x - points[page_no].x) <= 2 and abs(back.y - points[page_no].y) <= 2
        spans = [s for b in page.get_text("dict")["blocks"] for line in b.get("lines", [])
                 for s in line["spans"] if "Bonjour" in s["text"] or "Seconde" in s["text"]]
        assert len(spans) == 2
        for span in spans:
            assert expected_font in span["font"]
            assert abs(span["size"] - 18) <= 0.5
            assert span["color"] == 0xC81E1E
        lines = [line for b in page.get_text("dict")["blocks"] for line in b.get("lines", [])
                 if any("Bonjour" in s["text"] or "Seconde" in s["text"] for s in line["spans"])]
        m = page.rotation_matrix
        for line in lines:
            dx, dy = line["dir"]
            shown = (dx * m.a + dy * m.c, dx * m.b + dy * m.d)
            assert shown == pytest.approx((1, 0), abs=1e-6), (page_no, line["dir"])
        # The second line is below the first one on screen.
        second = next(w for w in words if w[4] == "Seconde")
        assert (pymupdf.Rect(second[:4]) * m).y0 > corner.y0 + 10


# ---- point 6: letters outside basic Latin ----------------------------------------

def test_windows_font_writes_letters_outside_basic_latin(tmp_path):
    _need_arial()
    _open(e03_pdfs.pages_pdf())
    _add_text(0, 100, 300, "Noël 20€ cœur Łódź Ω", font=ARIAL)
    doc = _saved(tmp_path)
    words = [w[4] for w in doc[0].get_text("words")]
    for word in ("Noël", "20€", "cœur", "Łódź", "Ω"):
        assert word in words, words


@pytest.mark.parametrize("font", ["helv", "tiro", "cour"])
def test_standard_font_refuses_a_character_it_cannot_write(font):
    _open(e03_pdfs.pages_pdf())
    with pytest.raises(DocumentError) as err:
        _add_text(0, 100, 300, "Prix : 20€ et cœur Ω", font=font)
    assert err.value.code == "unsupported_chars"
    assert err.value.extra["chars"] == "€œΩ"
    _unchanged()


def test_standard_font_writes_latin1_letters_as_they_are(tmp_path):
    _open(e03_pdfs.pages_pdf())
    _add_text(0, 100, 300, "Été déjà ça Noël ÀÉÎÕÜ ß ½ £", font="helv")
    words = [w[4] for w in _saved(tmp_path)[0].get_text("words")]
    for word in ("Été", "déjà", "ça", "Noël", "ÀÉÎÕÜ", "ß", "½", "£"):
        assert word in words


def test_every_character_the_check_accepts_is_written_back():
    """The rule of unsupported_chars for the standard fonts matches what PyMuPDF writes."""
    doc = pymupdf.open()
    accepted = [chr(c) for c in range(0x21, 0x250)
                if not overlay.unsupported_chars(chr(c), overlay.font_by_id("helv"))]
    for ch in accepted:
        doc.new_page(width=60, height=60).insert_text((10, 40), ch, fontname="helv", fontsize=20)
    lost = [ch for i, ch in enumerate(accepted) if doc[i].get_text().strip() != ch.strip()]  # a no-break space reads as a blank
    assert lost == []
    assert len(accepted) == 94 + 95


# ---- point 7: Windows font subset ------------------------------------------------

def test_windows_font_is_subset_and_light(tmp_path):
    _need_arial()
    _open(e03_pdfs.pages_pdf())
    _add_text(0, 100, 300, "Une ligne en Arial", font=ARIAL)
    with_arial = tmp_path / "arial.pdf"
    document.save(str(with_arial))
    document.close()
    _open(e03_pdfs.pages_pdf())
    _add_text(0, 100, 300, "Une ligne en Helvetica", font="helv")
    without = tmp_path / "helv.pdf"
    document.save(str(without))
    grown = with_arial.stat().st_size - without.stat().st_size
    assert grown < 150 * 1024, grown
    fonts = pymupdf.open(with_arial)[0].get_fonts()
    ours = [f for f in fonts if f[4].startswith(overlay.FONT_PREFIX)]
    assert ours and all("+" in f[3] for f in ours), fonts


# ---- point 17 (with 4 and 9): original content untouched -------------------------

def _font_streams(doc: pymupdf.Document) -> dict:
    """Name and file stream of each embedded font that is not ours."""
    out = {}
    for page in doc:
        for xref, _ext, _type, basefont, name, *_ in page.get_fonts():
            if name.startswith(overlay.FONT_PREFIX):
                continue
            buffer = doc.extract_font(xref)[3]
            out[(page.number, name)] = (basefont, buffer)
    return out


def _same_outside(before: pymupdf.Pixmap, after: pymupdf.Pixmap, hole: pymupdf.IRect) -> list:
    assert (before.width, before.height, before.n) == (after.width, after.height, after.n)
    stride, n = before.stride, before.n
    a, b = before.samples, after.samples
    bad = []
    for y in range(before.height):
        row = slice(y * stride, y * stride + before.width * n)
        if hole.y0 <= y < hole.y1:
            left = slice(y * stride, y * stride + max(hole.x0, 0) * n)
            right = slice(y * stride + min(hole.x1, before.width) * n, y * stride + before.width * n)
            if a[left] != b[left] or a[right] != b[right]:
                bad.append(y)
        elif a[row] != b[row]:
            bad.append(y)
    return bad


@pytest.mark.parametrize("font", ["helv", ARIAL])
def test_original_text_render_and_fonts_untouched(tmp_path, font):
    if font == ARIAL:
        _need_arial()
    source = e03_pdfs.pages_pdf()
    original = pymupdf.open(stream=source, filetype="pdf")
    texts = [p.get_text() for p in original]
    renders = [p.get_pixmap(alpha=False) for p in original]
    fonts = _font_streams(original)
    assert fonts and all(not basefont.count("+") for basefont, _ in fonts.values())
    _open(source)
    for page_no in range(3):
        point = _unrotated(page_no, SHOWN)
        _add_text(page_no, point.x, point.y, "Ajout", font=font)
    corner = _unrotated(1, pymupdf.Point(300, 300))
    far = _unrotated(1, pymupdf.Point(380, 340))
    rect = pymupdf.Rect(corner, far)
    rect.normalize()
    _add_image(1, rect, e03_pdfs.jpeg_image())
    doc = _saved(tmp_path)
    after = _font_streams(doc)
    assert {key: after.get(key) for key in fonts} == fonts  # every glyph of the original font kept
    for page_no, page in enumerate(doc):
        new_words = [w for w in page.get_text("words") if w[4] == "Ajout"]
        added = pymupdf.Rect(new_words[0][:4]) * page.rotation_matrix
        if page_no == 1:
            added |= pymupdf.Rect(page.get_image_rects(page.get_images()[0][0])[0]) * page.rotation_matrix
        assert page.get_text().replace("Ajout\n", "") == texts[page_no]
        hole = (added + (-2, -2, 2, 2)).irect
        assert _same_outside(renders[page_no], page.get_pixmap(alpha=False), hole) == []


def test_hook_does_nothing_without_added_font(tmp_path):
    doc = pymupdf.open(stream=e03_pdfs.pages_pdf(), filetype="pdf")
    doc[0].insert_text((100, 300), "Helvetica only", fontname="helv")

    def objects():
        return [(doc.xref_object(x), doc.xref_stream_raw(x) if doc.xref_is_stream(x) else None)
                for x in range(1, doc.xref_length())]

    before = objects()
    overlay.subset_added_fonts(doc)
    assert objects() == before


# ---- points 9 and 10: signature image -------------------------------------------

def test_image_at_its_rectangle_and_straight_on_screen(tmp_path):
    _open(e03_pdfs.pages_pdf())
    shown = pymupdf.Rect(150, 200, 270, 260)  # 2:1 like the JPEG, as displayed
    rects = {}
    for page_no in (0, 1, 2):
        with document.locked() as doc:
            rect = shown * doc[page_no].derotation_matrix
        rects[page_no] = rect
        _add_image(page_no, rect, e03_pdfs.jpeg_image())
    doc = _saved(tmp_path)
    for page_no, page in enumerate(doc):
        xref = page.get_images()[0][0]
        found = page.get_image_rects(xref)[0]
        assert tuple(found) == pytest.approx(tuple(rects[page_no]), abs=1), (page_no, found)
        pix = page.get_pixmap(alpha=False)
        left = pix.pixel(int(shown.x0 + 15), int(shown.y0 + 30))
        right = pix.pixel(int(shown.x1 - 15), int(shown.y0 + 30))
        assert left[0] > 180 and left[1] < 60, (page_no, left)    # red on the left
        assert right[1] > 160 and right[0] < 60, (page_no, right)  # green on the right


def test_png_alpha_keeps_its_transparency(tmp_path):
    source = e03_pdfs.pages_pdf()
    _open(source)
    rect = pymupdf.Rect(60, 620, 220, 700)  # over the yellow box of page 1, 2:1
    background = pymupdf.open(stream=source, filetype="pdf")[0].get_pixmap(alpha=False)
    _add_image(0, rect, e03_pdfs.png_alpha())
    page = _saved(tmp_path)[0]
    info = page.get_images(full=True)[0]
    assert info[1] != 0  # smask
    pix = page.get_pixmap(alpha=False)
    under = (int(rect.x1 - 20), int(rect.y0 + 40))
    assert pix.pixel(*under) == background.pixel(*under)
    assert background.pixel(*under)[2] < 100  # yellow, not blue nor white
    blue = pix.pixel(int(rect.x0 + 20), int(rect.y0 + 40))
    assert blue[2] > 200 and blue[0] < 50


@pytest.mark.parametrize("data", [e03_pdfs.not_image(), e03_pdfs.fake_png(), b"", b"\xff\xd8\xff"])
def test_unreadable_image_is_refused(data):
    with pytest.raises(DocumentError) as err:
        overlay.load_image(data)
    assert err.value.code == "not_image"


def test_image_path_checks_content_and_size(tmp_path, monkeypatch):
    fake = tmp_path / "photo.png"
    fake.write_bytes(e03_pdfs.not_image())
    with pytest.raises(DocumentError) as err:
        overlay.load_image_path(str(fake))
    assert err.value.code == "not_image"
    good = tmp_path / "signature.dat"
    good.write_bytes(e03_pdfs.png_alpha())
    assert overlay.load_image_path(str(good))["width"] == 80
    monkeypatch.setattr(overlay, "MAX_IMAGE_BYTES", 100)
    with pytest.raises(DocumentError) as err:
        overlay.load_image_path(str(good))
    assert err.value.code == "image_too_large"
    with pytest.raises(DocumentError) as err:
        overlay.load_image_path(str(tmp_path / "absent.png"))
    assert err.value.code == "file_not_found"


def test_image_outside_page_or_unknown_is_refused():
    _open(e03_pdfs.pages_pdf())
    held = overlay.load_image(e03_pdfs.jpeg_image())["id"]
    cases = [(0, [500, 800, 700, 900], held, "out_of_page"),
             (0, [10, 10, 10.5, 50], held, "invalid_input"),
             (0, [10, 10, 50], held, "invalid_input"),
             (0, [10, 10, float("nan"), 50], held, "invalid_input"),
             (0, [10, 10, 60, 50], "nope", "unknown_image"),
             (7, [10, 10, 60, 50], held, "no_such_page")]
    for page, rect, image, code in cases:
        with pytest.raises(DocumentError) as err:
            with document.locked() as doc:
                overlay.check_image(doc, page, rect, image)
        assert err.value.code == code, (rect, image)
    _unchanged()


# ---- points 13 to 15: AcroForm --------------------------------------------------

def _fields() -> dict:
    with document.locked() as doc:
        return {f["name"] + ("/" + f["on_state"] if f["kind"] == "radio" else ""): f
                for f in overlay.list_fields(doc)["fields"]}


def test_form_fields_listed_by_page_and_kind():
    _open(e03_pdfs.form_pdf())
    fields = _fields()
    kinds = {name: (f["page"], f["kind"], f["readonly"]) for name, f in fields.items()}
    assert kinds == {
        "nom": (0, "text", False), "accord": (0, "checkbox", False),
        "reponse/Oui": (0, "radio", False), "reponse/Non": (0, "radio", False),
        "ville": (0, "combobox", False), "fixe": (0, "text", True),
        "couleur": (1, "listbox", False), "remarque": (1, "text", False)}
    assert [o["value"] for o in fields["ville"]["options"]] == ["Paris", "Lyon", "Marseille"]
    assert fields["reponse/Oui"]["value"] is False and fields["reponse/Non"]["value"] is False


def test_form_values_written_and_read_back(tmp_path):
    _open(e03_pdfs.form_pdf())
    f = _fields()
    _set(0, f["nom"]["xref"], "Jean Dupont")
    _set(0, f["accord"]["xref"], True)
    _set(0, f["reponse/Oui"]["xref"], True)
    _set(0, f["reponse/Non"]["xref"], True)
    _set(0, f["ville"]["xref"], "Lyon")
    _set(1, f["couleur"]["xref"], "Vert")
    assert document.info()["undo_label"] == "Remplissage d'un champ"
    doc = _saved(tmp_path)
    pages = [doc[0], doc[1]]  # widgets live as long as their page
    by_name = {}
    for page in pages:
        for w in page.widgets():
            by_name.setdefault(w.field_name, []).append((w.field_value, w.on_state()))
    assert by_name["nom"][0][0] == "Jean Dupont"
    [(value, on_state)] = by_name["accord"]
    assert value == on_state != "Off"
    assert [on for value, on in by_name["reponse"] if value == on] == ["Non"]
    assert by_name["ville"][0][0] == "Lyon"
    assert by_name["couleur"][0][0] in ("Vert", ["Vert"])


def test_check_box_unchecked_again(tmp_path):
    _open(e03_pdfs.form_pdf())
    xref = _fields()["accord"]["xref"]
    _set(0, xref, True)
    _set(0, xref, False)
    w = [w for w in _saved(tmp_path)[0].widgets() if w.field_name == "accord"][0]
    assert w.field_value == "Off"


def test_read_only_field_and_bad_values_refused():
    _open(e03_pdfs.form_pdf())
    f = _fields()
    cases = [(0, f["fixe"]["xref"], "autre", "field_readonly"),
             (0, 99999, "x", "unknown_field"),
             (1, f["nom"]["xref"], "x", "unknown_field"),
             (0, f["ville"]["xref"], "Nice", "invalid_value"),
             (0, f["accord"]["xref"], "oui", "invalid_value"),
             (0, f["reponse/Oui"]["xref"], "Off", "invalid_value"),
             (0, f["nom"]["xref"], 12, "invalid_value"),
             (0, "12", "x", "invalid_input"),
             (5, f["nom"]["xref"], "x", "no_such_page")]
    for page, xref, value, code in cases:
        with pytest.raises(DocumentError) as err:
            _set(page, xref, value)
        assert err.value.code == code, (page, xref, value)
    _unchanged()


def test_xfa_only_and_hybrid_forms():
    _open(e03_pdfs.xfa_only_pdf())
    with document.locked() as doc:
        listed = overlay.list_fields(doc)
    assert listed == {"xfa": True, "fields": []}
    document.close()
    _open(e03_pdfs.hybrid_pdf())
    with document.locked() as doc:
        listed = overlay.list_fields(doc)
    assert listed["xfa"] is True and len(listed["fields"]) == 8
    document.close()
    _open(e03_pdfs.form_pdf())
    with document.locked() as doc:
        assert overlay.list_fields(doc)["xfa"] is False


def test_hybrid_form_stays_fillable(tmp_path):
    _open(e03_pdfs.hybrid_pdf())
    _set(0, _fields()["nom"]["xref"], "Hybride")
    doc = _saved(tmp_path)
    assert [w.field_value for w in doc[0].widgets() if w.field_name == "nom"] == ["Hybride"]
    assert overlay.has_xfa(doc)


# ---- refusals of the text route -------------------------------------------------

def test_text_inputs_out_of_bounds_are_refused():
    _open(e03_pdfs.pages_pdf())
    cases = [dict(page=9, code="no_such_page"), dict(page="0", code="invalid_input"),
             dict(page=True, code="invalid_input"), dict(size=1, code="size_out_of_range"),
             dict(size=500, code="size_out_of_range"), dict(size="12", code="invalid_input"),
             dict(color="red", code="bad_color"), dict(color="#12345", code="bad_color"),
             dict(color=None, code="bad_color"), dict(text="  \n ", code="empty_text"),
             dict(text=None, code="invalid_input"), dict(x=-50, code="out_of_page"),
             dict(y=5000, code="out_of_page"), dict(x=float("inf"), code="invalid_input"),
             dict(text="x" * (overlay.MAX_TEXT + 1), code="text_too_long")]
    for case in cases:
        code = case.pop("code")
        args = dict(page=0, x=100, y=100, text="Bonjour", font="helv", size=12, color="#000000")
        args.update(case)
        with pytest.raises(DocumentError) as err:
            _add_text(**args)
        assert err.value.code == code, case
    _unchanged()


# ---- B08, reversed on 2026-11-21: a path on the network is read where it is --------
# The human asked to open files on a NAS; only the device namespace stays refused.

def _no_file_system(monkeypatch):
    """Make every access to the file system fail the test: a refusal must come first."""
    def forbidden(*args, **kwargs):
        raise AssertionError(f"file system reached with {args!r}")
    for name in ("isfile", "getsize", "exists", "realpath"):
        monkeypatch.setattr(overlay.os.path, name, forbidden)
    monkeypatch.setattr(overlay.os, "readlink", forbidden)
    monkeypatch.setattr("builtins.open", forbidden)


@pytest.mark.parametrize("path, spelled", [
    (r"\\hote\partage\s.png", r"\\hote\partage\s.png"),
    ("//hote/partage/s.png", r"\\hote\partage\s.png"),
    (r"\\192.0.2.1\partage\s.png", r"\\192.0.2.1\partage\s.png"),
    (r"\\?\UNC\hote\partage\s.png", r"\\hote\partage\s.png"),
    ("//?/UNC/hote/partage/s.png", r"\\hote\partage\s.png"),
    (r"\/hote/partage/s.png", r"\\hote\partage\s.png"),
    (r"\\?\C:\Windows\win.ini", r"C:\Windows\win.ini"),
    ("Z:/images/s.png", r"Z:\images\s.png"),
])
def test_network_paths_are_accepted_in_their_short_spelling(path, spelled):
    assert overlay.checked_path(path) == spelled


def test_a_network_image_is_read_where_it_is(monkeypatch):
    # Simulated share: the test never reaches the network, it sees the path asked of the system.
    asked = []
    monkeypatch.setattr(overlay.os.path, "isfile", lambda p: asked.append(p) or False)
    with pytest.raises(DocumentError) as err:
        overlay.load_image_path(r"\\hote\partage\s.png")
    assert err.value.code == "file_not_found" and asked == [r"\\hote\partage\s.png"]


@pytest.mark.parametrize("path", [
    r"\\.\C:\Windows\win.ini", r"\\.\pipe\p", r"\\?\GLOBALROOT\Device\HarddiskVolume1\s.png",
    r"\\?\Volume{00000000-0000-0000-0000-000000000000}\s.png", r"\??\C:\Windows\win.ini",
    r"\\.\UNC\hote\partage\s.png", r"\\hote", r"\\hote\partage"])
def test_device_paths_refused_before_any_access(monkeypatch, path):
    _no_file_system(monkeypatch)
    with pytest.raises(DocumentError) as err:
        overlay.load_image_path(path)
    assert err.value.code == "invalid_input"


@pytest.mark.parametrize("path", ["s.png", r"dossier\s.png", "C:s.png", r"\Windows\win.ini"])
def test_paths_not_absolute_refused_before_any_access(monkeypatch, path):
    # A relative path would be read against the current folder, which nobody chose.
    _no_file_system(monkeypatch)
    with pytest.raises(DocumentError) as err:
        overlay.load_image_path(path)
    assert err.value.code == "invalid_input"


def test_local_junction_is_followed(tmp_path):
    import subprocess
    real = tmp_path / "vrai"
    real.mkdir()
    (real / "s.png").write_bytes(e03_pdfs.png_alpha())
    junction = tmp_path / "jonction"
    subprocess.run(["cmd", "/c", "mklink", "/J", str(junction), str(real)], check=True, capture_output=True)
    assert overlay.load_image_path(str(junction / "s.png"))["width"] == 80


# ---- B11 and B13: an image is accepted only if it decodes whole, under a pixel bound --

def _png_header(width: int, height: int) -> bytes:
    import struct
    import zlib
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    chunk = struct.pack(">I", 13) + b"IHDR" + ihdr + struct.pack(">I", zlib.crc32(b"IHDR" + ihdr))
    return b"\x89PNG\r\n\x1a\n" + chunk + b"\x00" * 64


def _jpeg_declaring(width: int, height: int) -> bytes:
    data = bytearray(e03_pdfs.jpeg_image())
    i = min(data.find(m) for m in (b"\xff\xc0", b"\xff\xc1", b"\xff\xc2") if m in data)
    data[i + 5:i + 9] = height.to_bytes(2, "big") + width.to_bytes(2, "big")
    return bytes(data)


@pytest.mark.parametrize("data", [_png_header(20000, 20000), _png_header(7000, 6000),
                                  _jpeg_declaring(65000, 65000), _jpeg_declaring(8000, 5001)])
def test_image_declaring_too_many_pixels_refused_before_decoding(monkeypatch, data):
    monkeypatch.setattr(overlay.pymupdf, "Pixmap", lambda *a: pytest.fail("decoded"))
    with pytest.raises(DocumentError) as err:
        overlay.load_image(data)
    assert err.value.code == "image_too_many_pixels"


@pytest.mark.parametrize("data", [e03_pdfs.png_alpha(), e03_pdfs.jpeg_image()])
def test_image_at_the_pixel_bound_is_read_one_more_is_refused(monkeypatch, data):
    pixels = overlay.load_image(data)
    monkeypatch.setattr(overlay, "MAX_IMAGE_PIXELS", pixels["width"] * pixels["height"])
    assert overlay.load_image(data)["width"] == pixels["width"]
    monkeypatch.setattr(overlay, "MAX_IMAGE_PIXELS", pixels["width"] * pixels["height"] - 1)
    with pytest.raises(DocumentError) as err:
        overlay.load_image(data)
    assert err.value.code == "image_too_many_pixels"


def _truncated():
    png, jpeg = e03_pdfs.png_alpha(), e03_pdfs.jpeg_image()
    return [png[:60], png[:-5], png[:-20], jpeg[:len(jpeg) // 2], jpeg[:-10], jpeg[:-2]]


@pytest.mark.parametrize("data", _truncated())
def test_truncated_image_refused_by_bytes_and_by_path(tmp_path, data):
    with pytest.raises(DocumentError) as err:
        overlay.load_image(data)
    assert err.value.code == "not_image"
    path = tmp_path / "coupe.img"
    path.write_bytes(data)
    with pytest.raises(DocumentError) as err:
        overlay.load_image_path(str(path))
    assert err.value.code == "not_image"


# ---- B10: added text keeps every glyph across successive saves ------------------

def test_text_read_back_after_three_save_and_reopen_cycles(tmp_path):
    fonts = [ARIAL, "win:times.ttf", "helv"]
    if not all(any(f["id"] == x for f in overlay.list_fonts()) for x in fonts):
        pytest.skip("Arial or Times New Roman is not installed")
    source = e03_pdfs.pages_pdf()
    original = _font_streams(pymupdf.open(stream=source, filetype="pdf"))
    _open(source)
    written = []
    for cycle in range(3):
        for n, font in enumerate(fonts):
            for page_no in (0, 1):
                words = f"c{cycle}{'abcdefghij'[n + 3 * cycle]}{'QWERTYUIOP'[n + 3 * cycle]}{page_no}"
                point = _unrotated(page_no, pymupdf.Point(60 + 150 * n, 80 + 40 * cycle))
                _add_text(page_no, point.x, point.y, words, font=font, size=14, color="#000000")
                written.append((page_no, words))
        target = tmp_path / f"cycle{cycle}.pdf"
        document.save(str(target))
        document.open_path(str(target), discard=True)
    doc = pymupdf.open(target)
    for page_no, words in written:
        assert words in doc[page_no].get_text("text").split(), (page_no, words, doc[page_no].get_text())
    after = _font_streams(doc)
    assert {key: after.get(key) for key in original} == original  # recette 17


# ---- B09: a field write carries the revision it was typed for -------------------

def _token():
    with document.locked() as doc:
        return overlay.doc_token(doc)


def _refused(token, code="stale_document"):
    with document.locked() as doc:
        with pytest.raises(DocumentError) as err:
            overlay.check_token(doc, token)
    assert err.value.code == code, token


def test_document_token_kept_by_writes_and_saves_changed_by_open_undo_redo(tmp_path):
    _open(e03_pdfs.form_pdf())
    first = _token()
    with document.locked() as doc:
        nom = next(f for f in overlay.list_fields(doc)["fields"] if f["name"] == "nom")
    _set(nom["page"], nom["xref"], "Jeanne")
    document.save(str(tmp_path / "f.pdf"))
    assert _token() == first  # a write and a save keep the document
    for value in (None, 3, True):
        _refused(value, "invalid_input")
    document.undo()
    after_undo = _token()
    assert after_undo != first
    _refused(first)
    document.redo()
    assert _token() not in (first, after_undo)
    _refused(after_undo)
    document.open_bytes(e03_pdfs.form_pdf(), name="b.pdf", discard=True)
    assert _token() not in (first, after_undo)
    _refused(first)


def test_field_value_with_a_control_character_refused():
    _open(e03_pdfs.form_pdf())
    with document.locked() as doc:
        nom = next(f for f in overlay.list_fields(doc)["fields"] if f["name"] == "nom")
        for value in ("a\x00b", "a\x1bb", "a\x7fb"):
            with pytest.raises(DocumentError) as err:
                overlay.check_field(doc, nom["page"], nom["xref"], value)
            assert err.value.code == "invalid_value"
    _unchanged()

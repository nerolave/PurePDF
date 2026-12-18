"""Step 53, the engine without interface: the reading of a range, « PDF vers Word » on a range,
the stamps (content, place, rotation and formats, one step of undo, objects untouched, real text,
300 pages), the preview and the stale revision. The PDF files come from tests/fixtures/e53_pdfs.py.
"""

from __future__ import annotations

import datetime
import time

import docx
import pymupdf
import pytest

from app.engine import convert, document, pages, tampons
from app.engine.document import DocumentError
from fixtures import e53_pdfs as f

DAY = datetime.date(2026, 11, 29)
RED = "#ff0000"


# ---- the reading of a range --------------------------------------------------------------

@pytest.mark.parametrize("text, expected", [
    ("3", [2]), ("2-5", [1, 2, 3, 4]), ("1,4,7-9", [0, 3, 6, 7, 8]), (" 1 , 4 , 7 - 9 ", [0, 3, 6, 7, 8]),
    ("4,1", [0, 3]), ("2,2,1-3", [0, 1, 2]), ("12", [11]), ("5-5", [4]),
])
def test_a_range_reads_as_a_print_dialog(text, expected):
    assert pages.parse_range(text, 12) == expected


@pytest.mark.parametrize("text, reason, extra", [
    ("", "empty", {}), ("   ", "empty", {}), ("abc", "unreadable", {"part": "abc"}),
    ("1,,3", "unreadable", {"part": ""}), ("1;3", "unreadable", {"part": "1;3"}), ("-3", "unreadable", {}),
    ("2.5", "unreadable", {}), ("0", "zero", {}), ("0-3", "zero", {}), ("5-2", "reversed", {"part": "5-2"}),
    ("14", "beyond", {"page": 14, "count": 12}), ("10-14", "beyond", {"page": 14, "count": 12}),
    ("13-20", "beyond", {"page": 13, "count": 12}),
])
def test_a_range_badly_written_is_refused_with_its_reason(text, reason, extra):
    with pytest.raises(DocumentError) as caught:
        pages.parse_range(text, 12)
    assert caught.value.code == "bad_range"
    assert caught.value.extra["reason"] == reason
    for key, value in extra.items():
        assert caught.value.extra[key] == value


# B06: every kind of space, around the separators and between digits, each with its answer
# (a list of pages, or the reason and part of the refusal).
NBSP, THIN, NNBSP, IDEO = " ", " ", " ", "　"


@pytest.mark.parametrize("text, expected", [
    # around the separators and at both ends: read
    ("1 ,5", [0, 4]), ("1, 5", [0, 4]), (" 1,5 ", [0, 4]), ("2 - 4", [1, 2, 3]), ("2 -4", [1, 2, 3]),
    ("2- 4", [1, 2, 3]), (f"1,{NBSP}5", [0, 4]), (f"2{NBSP}-{NBSP}4", [1, 2, 3]),
    (f"{THIN}3{THIN}", [2]), (f"2{NNBSP}-{NNBSP}4", [1, 2, 3]), ("\t1\t,\t5\t", [0, 4]),
    (f"{IDEO}7-9{IDEO}", [6, 7, 8]), ("1 ,\n5", [0, 4]),
    # between two digits: refused, never a number made of both
    ("1 5", ("unreadable", "1 5")), (f"1{NBSP}5", ("unreadable", f"1{NBSP}5")),
    (f"1{THIN}5", ("unreadable", f"1{THIN}5")), (f"1{NNBSP}5", ("unreadable", f"1{NNBSP}5")),
    ("1\t5", ("unreadable", "1\t5")), (f"1{IDEO}5", ("unreadable", f"1{IDEO}5")),
    ("2 3-4 0", ("unreadable", "2 3-4 0")), ("2-1 0", ("unreadable", "2-1 0")),
    ("1 0-12", ("unreadable", "1 0-12")), ("1,2 3", ("unreadable", "2 3")),
    ("1​5", ("unreadable", "1​5")),
    # separators doubled, missing or first
    ("1,,5", ("unreadable", "")), (",1", ("unreadable", "")), ("1,", ("unreadable", "")),
    (", ,", ("unreadable", "")), ("-5", ("unreadable", "-5")), ("1--5", ("unreadable", "1--5")),
    ("1-", ("unreadable", "1-")), ("1-2-3", ("unreadable", "1-2-3")), ("1 - - 3", ("unreadable", "1 - - 3")),
    ("5 - 2", ("reversed", "5 - 2")),
])
def test_spaces_are_allowed_around_separators_only(text, expected):
    if isinstance(expected, list):
        assert pages.parse_range(text, 12) == expected
        return
    with pytest.raises(DocumentError) as caught:
        pages.parse_range(text, 12)
    assert caught.value.code == "bad_range"
    assert (caught.value.extra["reason"], caught.value.extra.get("part")) == expected


# B07: every field of the three routes of the step, sent with each wrong type, is refused by a
# 4xx with a code, never a 500. A value that is the right type for its field is accepted.
WRONG = {"list": ["x"], "object": {"a": 1}, "null": None, "bool": True, "float": 1.5, "long": "9" * 100_000}
STAMP_FIELDS = ("kind", "format", "first", "text", "place", "margin", "size", "font", "color")
# (field, kind of value) accepted because the value is of the field's type
ACCEPTED = {("margin", "float"), ("zoom", "float"), ("pages", "null"),
            ("revision", "null")}
GOOD_STAMP = {"kind": "text", "text": "Copie", "format": "n", "first": 1, "place": "bottom-center",
              "margin": 20, "size": 10, "font": "sans", "color": "#000000"}
ROUTES = {
    "/api/tampons/stamp": {"stamp": GOOD_STAMP, "pages": [0], "revision": None},
    "/api/tampons/preview": {"stamp": GOOD_STAMP, "page": 0, "pages": [0], "zoom": 0.5, "revision": None},
    "/api/pages/range": {"text": "1-2", "revision": None},
}


@pytest.mark.parametrize("route", ROUTES)
def test_each_field_of_a_wrong_type_is_refused_with_a_code_never_a_500(route, tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from app.server import create_app
    monkeypatch.setenv("EDITEUR_PDF_PREFERENCES", str(tmp_path / "preferences.json"))
    client = TestClient(create_app(token="t53", port=8053), base_url="http://127.0.0.1:8053",
                        raise_server_exceptions=False)
    base = ROUTES[route]
    fields = [*(k for k in base if k != "stamp"), *(("stamp", k) for k in STAMP_FIELDS if "stamp" in base)]
    if "stamp" in base:
        fields.append("stamp")
    wrong = []
    for field in fields:
        for kind, value in WRONG.items():
            body = {**base, "stamp": dict(GOOD_STAMP)} if "stamp" in base else dict(base)
            if isinstance(field, tuple):
                body["stamp"][field[1]] = value
            else:
                body[field] = value
            document.close()
            document.open_bytes(f.long_pdf(3), name="l.pdf")
            r = client.post(route, json=body, headers={"X-Editor-Token": "t53"})
            name = field[1] if isinstance(field, tuple) else field
            if (name, kind) in ACCEPTED:
                ok = r.status_code == 200
            else:
                try:
                    code = r.json().get("error")
                except ValueError:
                    code = None
                ok = 400 <= r.status_code < 500 and isinstance(code, str) and code
            if not ok:
                wrong.append(f"{name}={kind}: {r.status_code} {r.text[:100]}")
    assert wrong == [], "\n".join(wrong)


def test_read_range_reads_the_open_document_and_its_revision():
    document.open_bytes(f.long_pdf(12), name="l.pdf")
    rev = document.info()["revision"]
    assert pages.read_range("1-3", rev) == {"pages": [0, 1, 2], "page_count": 12}
    with pytest.raises(DocumentError) as caught:
        pages.read_range("1", rev + 1000)
    assert caught.value.code == "stale_revision" and caught.value.status == 409


# ---- PDF to Word on a range -----------------------------------------------------------------

def _docx_text(path) -> str:
    return "\n".join(p.text for p in docx.Document(str(path)).paragraphs)


def test_word_of_a_range_holds_only_its_pages_in_order(tmp_path):
    document.open_bytes(f.long_pdf(6), name="l.pdf")
    out = tmp_path / "plage.docx"
    convert.pdf_to_word(str(out), pages=[4, 1])
    text = _docx_text(out)
    assert "Feuille 2" in text and "Feuille 5" in text
    assert text.index("Feuille 2") < text.index("Feuille 5")
    for k in (1, 3, 4, 6):
        assert f"Feuille {k}" not in text
    assert document.info()["page_count"] == 6 and not document.info()["modified"]


def test_word_without_pages_converts_every_page_as_before(tmp_path):
    document.open_bytes(f.long_pdf(3), name="l.pdf")
    out = tmp_path / "tout.docx"
    convert.pdf_to_word(str(out))
    text = _docx_text(out)
    assert all(f"Feuille {k}" in text for k in (1, 2, 3))


def test_word_refusals_hold_for_a_range(tmp_path):
    document.open_bytes(f.no_copy_pdf(), name="secret.pdf")
    for given in (None, [1]):
        with pytest.raises(DocumentError) as caught:
            convert.pdf_to_word(str(tmp_path / "s.docx"), pages=given)
        assert caught.value.code == "would_remove_protection"
        with pytest.raises(DocumentError) as caught:
            convert.pdf_to_word(str(tmp_path / "absent" / "s.docx"), pages=given)
        assert caught.value.code == "folder_not_found"
    assert not (tmp_path / "s.docx").exists()
    with pytest.raises(DocumentError) as caught:
        convert.pdf_to_word(str(tmp_path / "s.docx"), pages=[7], confirm_unprotect=True)
    assert caught.value.code == "bad_pages"
    convert.pdf_to_word(str(tmp_path / "s.docx"), pages=[1], confirm_unprotect=True)
    assert "Secret 2" in _docx_text(tmp_path / "s.docx")


def test_a_page_without_text_converts_as_the_whole_document_does(tmp_path):
    document.open_bytes(f.mixed_pdf(), name="m.pdf")
    blank = f.index_of("vide")
    convert.pdf_to_word(str(tmp_path / "vide.docx"), pages=[blank])
    assert (tmp_path / "vide.docx").stat().st_size > 0
    assert _docx_text(tmp_path / "vide.docx").strip() == ""


# ---- stamps: content -------------------------------------------------------------------------

def _texts(numbers=None) -> list[str]:
    with document.locked() as d:
        return [d[n].get_text() for n in (numbers if numbers is not None else range(d.page_count))]


@pytest.mark.parametrize("spec, expected", [
    ({"kind": "number"}, ["1", "2", "3", "4"]),
    ({"kind": "number", "format": "n_total"}, ["1 / 4", "2 / 4", "3 / 4", "4 / 4"]),
    ({"kind": "number", "format": "page_n_total", "first": 5}, ["Page 5 sur 8", "Page 6 sur 8", "Page 7 sur 8", "Page 8 sur 8"]),
    ({"kind": "text", "text": "  Rapport annuel  "}, ["Rapport annuel"] * 4),
    ({"kind": "copy"}, ["Copie"] * 4),
    ({"kind": "received"}, ["Reçu le 29 novembre 2026"] * 4),
])
def test_each_content_is_laid_as_real_text(spec, expected):
    document.open_bytes(f.long_pdf(4), name="l.pdf")
    reply = tampons.stamp(spec, today=DAY)
    assert reply["stamped"] == 4 and reply["skipped"] == []
    for text, wanted in zip(_texts(), expected):
        assert wanted in text.splitlines(), (text, wanted)


def test_numbers_follow_the_range_and_their_total_is_the_last_number():
    document.open_bytes(f.long_pdf(6), name="l.pdf")
    tampons.stamp({"kind": "number", "format": "n_total", "first": 1}, pages=[1, 3, 4])
    texts = _texts()
    assert "1 / 3" in texts[1] and "2 / 3" in texts[3] and "3 / 3" in texts[4]
    assert all("/" not in texts[n] for n in (0, 2, 5))


def test_the_first_of_the_month_reads_1er():
    assert tampons.french_date(datetime.date(2026, 3, 1)) == "1er mars 2026"


@pytest.mark.parametrize("change, code", [
    ({"kind": "logo"}, "stamp_bad_kind"), ({"format": "roman"}, "stamp_bad_format"),
    ({"first": -1}, "stamp_bad_first"), ({"first": 1.5}, "stamp_bad_first"), ({"first": 100000}, "stamp_bad_first"),
    ({"place": "middle"}, "stamp_bad_place"), ({"margin": -1}, "stamp_bad_margin"), ({"margin": 145}, "stamp_bad_margin"),
    ({"margin": True}, "stamp_bad_margin"), ({"size": 5}, "stamp_bad_size"), ({"size": 73}, "stamp_bad_size"),
    ({"size": "10"}, "stamp_bad_size"), ({"font": "comic"}, "stamp_bad_font"), ({"color": "red"}, "stamp_bad_color"),
    ({"kind": "text", "text": ""}, "stamp_bad_text"), ({"kind": "text", "text": "a\nb"}, "stamp_bad_text"),
    ({"kind": "text", "text": "x" * 201}, "stamp_bad_text"), ({"kind": "text", "text": "\U0001F600"}, "stamp_glyph"),
])
def test_settings_out_of_bounds_are_refused_and_nothing_changes(change, code):
    document.open_bytes(f.long_pdf(2), name="l.pdf")
    before = document.info()
    with pytest.raises(DocumentError) as caught:
        tampons.stamp({"kind": "number", **change})
    assert caught.value.code == code
    after = document.info()
    assert after["revision"] == before["revision"] and not after["can_undo"]


# ---- stamps: place, rotation and formats -------------------------------------------------------

def _ink(page: pymupdf.Page):
    """The box (x0, y0, x1, y1) of the red ink of ``page`` rendered as shown, at 1 pixel a point."""
    pix = page.get_pixmap(alpha=False)
    samples, n, w = pix.samples, pix.n, pix.width
    xs, ys = [], []
    for y in range(pix.height):
        row = y * pix.stride
        for x in range(w):
            r, g, b = samples[row + x * n:row + x * n + 3]
            if r > 180 and g < 110 and b < 110:
                xs.append(x)
                ys.append(y)
    return (min(xs), min(ys), max(xs) + 1, max(ys) + 1) if xs else None


SHOWN = ["a4", "paysage", "a3", "r90", "r180", "r270", "recadree", "groupe", "formulaire", "vide"]


@pytest.mark.parametrize("place", tampons.PLACES)
def test_the_stamp_goes_to_its_place_in_the_margin_of_each_page_as_shown(place):
    document.open_bytes(f.mixed_pdf(), name="m.pdf")
    margin, size = 30, 14
    tampons.stamp({"kind": "copy", "place": place, "margin": margin, "size": size, "color": RED})
    vertical, horizontal = place.split("-")
    wrong = []
    with document.locked() as d:
        for label in SHOWN:
            page = d[f.index_of(label)]
            w, h = page.rect.width, page.rect.height
            box = _ink(page)
            if box is None:
                wrong.append((label, "no ink"))
                continue
            x0, y0, x1, y1 = box
            if vertical == "top":
                ok_v = margin - 1 <= y0 <= margin + 0.45 * size and y1 <= margin + 1.5 * size
            else:
                ok_v = h - margin - 1.5 * size <= y0 and h - margin - 0.35 * size <= y1 <= h - margin + 1
            if horizontal == "left":
                ok_h = margin - 1 <= x0 <= margin + 3
            elif horizontal == "right":
                ok_h = w - margin - 3 <= x1 <= w - margin + 1
            else:
                ok_h = abs((x0 + x1) / 2 - w / 2) <= 3
            if not (ok_v and ok_h):
                wrong.append((label, (w, h), box))
    assert wrong == []


def _band(page: pymupdf.Page, box) -> bytes:
    clip = pymupdf.Rect(box)
    return page.get_pixmap(alpha=False, clip=clip).samples


def test_the_stamp_reads_upright_on_every_rotation():
    """The ink of « Copie » on the turned pages is the very image of the one on the page not
    turned: upright, never sideways nor upside down."""
    document.open_bytes(f.mixed_pdf(), name="m.pdf")
    tampons.stamp({"kind": "copy", "place": "top-left", "margin": 30, "size": 20, "color": RED})
    with document.locked() as d:
        reference = d[f.index_of("a4")]
        box = _ink(reference)
        image = _band(reference, box)
        for label in ("r90", "r180", "r270", "recadree"):
            page = d[f.index_of(label)]
            assert _ink(page) == box, label
            other = _band(page, box)
            differing = sum(1 for a, b in zip(image, other) if abs(a - b) > 60)
            assert differing <= len(image) // 50, (label, differing)


def test_a_page_too_small_is_named_and_the_others_are_stamped():
    document.open_bytes(f.mixed_pdf(), name="m.pdf")
    reply = tampons.stamp({"kind": "number", "format": "page_n_total", "size": 10, "margin": 10})
    tiny = f.index_of("minuscule")
    assert reply["skipped"] == [tiny + 1]
    assert reply["stamped"] == len(f.MIXED) - 1
    texts = _texts()
    assert "sur" not in texts[tiny]
    assert f"Page {tiny + 2} sur {len(f.MIXED)}" in texts[tiny + 1]


def test_no_page_large_enough_changes_nothing():
    document.open_bytes(f.mixed_pdf(), name="m.pdf")
    tiny = f.index_of("minuscule")
    before = document.info()
    with pytest.raises(DocumentError) as caught:
        tampons.stamp({"kind": "copy", "size": 30}, pages=[tiny])
    assert caught.value.code == "stamp_no_page_fits" and caught.value.extra["skipped"] == [tiny + 1]
    after = document.info()
    assert after["revision"] == before["revision"] and not after["can_undo"] and not after["modified"]


# ---- stamps: one step of undo, objects untouched, transparency group ---------------------------

def _objects(d: pymupdf.Document):
    widgets = [(n, w.field_name, tuple(w.rect)) for n in range(d.page_count) for w in d[n].widgets()]
    links = [(n, l["kind"], tuple(l["from"])) for n in range(d.page_count) for l in d[n].get_links()]
    return widgets, links, d.get_toc()


def test_one_step_of_undo_and_forms_links_bookmarks_untouched():
    document.open_bytes(f.mixed_pdf(), name="m.pdf")
    with document.locked() as d:
        objects = _objects(d)
        renders = [d[n].get_pixmap(alpha=False).samples for n in range(d.page_count)]
        assert len(objects[0]) == 1 and len(objects[1]) == 1 and len(objects[2]) == 2
    tampons.stamp({"kind": "number", "format": "n_total", "color": RED})
    info = document.info()
    assert info["can_undo"] and info["undo_label"] == "Numéros et tampons" and info["modified"]
    with document.locked() as d:
        assert _objects(d) == objects
        assert d[f.index_of("formulaire")].widgets().__next__().field_value == "Dupont"
    document.undo()
    info = document.info()
    assert not info["can_undo"] and not info["modified"]
    with document.locked() as d:
        assert _objects(d) == objects
        assert [d[n].get_pixmap(alpha=False).samples for n in range(d.page_count)] == renders


def test_a_page_with_its_own_transparency_group_keeps_its_rendering():
    document.open_bytes(f.mixed_pdf(), name="m.pdf")
    n = f.index_of("groupe")
    with document.locked() as d:
        before = d[n].get_pixmap(alpha=False)
    tampons.stamp({"kind": "copy", "place": "bottom-right", "color": RED}, pages=[n])
    with document.locked() as d:
        page = d[n]
        assert document._own_transparency_group(d, page.xref)
        after = page.get_pixmap(alpha=False)
        box = _ink(page)
    assert box is not None
    # every row above the band of the stamp renders as before
    row = before.stride
    assert before.samples[:row * (box[1] - 2)] == after.samples[:row * (box[1] - 2)]
    document.undo()
    with document.locked() as d:
        assert d[n].get_pixmap(alpha=False).samples == before.samples


def test_the_stamp_survives_a_save_and_is_searchable(tmp_path):
    document.open_bytes(f.mixed_pdf(), name="m.pdf")
    tampons.stamp({"kind": "text", "text": "Confidentiel société", "place": "top-center"})
    out = tmp_path / "tampon.pdf"
    document.save(str(out))
    with pymupdf.open(str(out)) as saved:
        for label in ("a4", "r90", "recadree", "groupe"):
            page = saved[f.index_of(label)]
            assert page.search_for("Confidentiel société"), label


# ---- 300 pages -----------------------------------------------------------------------------------

def _font_objects(d: pymupdf.Document, base: str) -> set[int]:
    return {x for x in range(1, d.xref_length())
            if d.xref_get_key(x, "BaseFont") == ("name", "/" + base)}


def test_300_pages_in_less_than_ten_seconds_with_one_font_object(capsys):
    data = f.long_pdf(300)
    document.open_bytes(data, name="long.pdf")
    with document.locked() as d:
        fonts_before = _font_objects(d, "Helvetica")
        weight_before = len(d.tobytes(garbage=3, deflate=True))
    start = time.perf_counter()
    reply = tampons.stamp({"kind": "number", "format": "page_n_total"})
    elapsed = time.perf_counter() - start
    assert reply["stamped"] == 300
    assert elapsed < 10, elapsed
    with document.locked() as d:
        added = _font_objects(d, "Helvetica") - fonts_before
        assert len(added) == 1, added
        weight_after = len(d.tobytes(garbage=3, deflate=True))
        assert "Page 300 sur 300" in d[299].get_text()
    with capsys.disabled():
        print(f"\n300 pages stamped in {elapsed:.2f} s, file {weight_before} -> {weight_after} bytes")


# ---- revision and preview -------------------------------------------------------------------------

def test_a_stale_revision_is_refused():
    document.open_bytes(f.long_pdf(3), name="l.pdf")
    rev = document.info()["revision"]
    with pytest.raises(DocumentError) as caught:
        tampons.stamp({"kind": "copy"}, revision=rev + 1000)
    assert caught.value.code == "stale_revision" and caught.value.status == 409
    assert not document.info()["can_undo"]
    tampons.stamp({"kind": "copy"}, revision=rev)
    assert document.info()["can_undo"]


def test_the_preview_draws_the_page_and_changes_nothing():
    document.open_bytes(f.mixed_pdf(), name="m.pdf")
    before = document.info()
    n = f.index_of("r90")
    shown = tampons.preview({"kind": "copy", "place": "top-left", "margin": 30, "size": 20, "color": RED},
                            n, zoom=1.0, revision=before["revision"])
    assert shown["fits"] and shown["in_range"]
    pix = pymupdf.Pixmap(shown["png"])
    with document.locked() as d:
        assert (pix.width, pix.height) == (int(d[n].rect.width), int(d[n].rect.height))
        assert "Copie" not in d[n].get_text()
    as_image = pymupdf.open("png", shown["png"])
    assert as_image is not None
    after = document.info()
    for key in ("revision", "modified", "can_undo", "page_revisions"):
        assert after[key] == before[key], key
    tiny = f.index_of("minuscule")
    assert not tampons.preview({"kind": "copy", "size": 30}, tiny)["fits"]
    assert not tampons.preview({"kind": "copy"}, 0, pages=[1])["in_range"]


def test_the_preview_zoom_is_bounded():
    document.open_bytes(f.long_pdf(1), name="l.pdf")
    big = pymupdf.Pixmap(tampons.preview({"kind": "copy"}, 0, zoom=1e9)["png"])
    assert big.width * big.height <= document.MAX_PIXELS
    with pytest.raises(DocumentError) as caught:
        tampons.preview({"kind": "copy"}, 0, zoom="nan")
    assert caught.value.code == "bad_request"
    with pytest.raises(DocumentError) as caught:
        tampons.preview({"kind": "copy"}, 5)
    assert caught.value.code == "no_such_page"

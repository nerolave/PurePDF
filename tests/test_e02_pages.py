"""Step 02, engine and routes: page operations and conversions, without the page.

"Read back" means reopened by pymupdf.open from the file written on disk.
"""

from __future__ import annotations

import logging
import os
import time

import httpx
import pymupdf
import pytest

from app.engine import convert, document, pages
from app.engine.document import DocumentError
from fixtures import e02_pdfs as f

W = f.WORDS


def _open(data=None, name="doc.pdf"):
    return document.open_bytes(data or f.words_pdf(), name=name)


def _state():
    with document.locked() as doc:
        return f.page_words(doc), [p.rotation for p in doc]


def _saved(tmp_path, name="out.pdf"):
    target = tmp_path / name
    document.save(str(target), overwrite=True)
    doc = pymupdf.open(target)
    try:
        return f.page_words(doc), [p.rotation for p in doc]
    finally:
        doc.close()


@pytest.fixture
def api(make_server):
    server = make_server()

    def call(path, **kwargs):
        return httpx.post(server.url + path, headers=server.headers(), timeout=60, **kwargs)

    return call


# ---- rotate ---------------------------------------------------------------------

def test_rotate_adds_to_the_rotation_of_the_selection_only(tmp_path):
    _open(f.rotated_pdf())
    info = pages.rotate([1, 2], 90)
    assert [p["rotation"] for p in info["pages"]] == [0, 180, 90]
    assert info["modified"] and info["undo_label"] == "Rotation des pages"
    pages.rotate([0], -90)
    assert _state()[1] == [270, 180, 90]
    assert _saved(tmp_path) == (W[:3], [270, 180, 90])


def test_rotate_all_and_four_turns_give_back_the_rotation():
    _open(f.rotated_pdf())
    for _ in range(4):
        pages.rotate(None, 90)
    assert _state()[1] == [0, 90, 0]
    for _ in range(4):
        pages.rotate(None, -90)
    assert _state()[1] == [0, 90, 0]
    pages.rotate(None, -90)
    assert _state()[1] == [270, 0, 270]


@pytest.mark.parametrize("bad", [[], [3], [-1], [0, 0], ["0"], [True], "0", 1.0, [0.0]])
def test_bad_page_lists_are_refused_without_effect(bad):
    _open(f.rotated_pdf())
    with pytest.raises(DocumentError) as err:
        pages.rotate(bad, 90)
    assert err.value.code == "bad_pages"
    assert _state()[1] == [0, 90, 0] and not document.is_modified()


@pytest.mark.parametrize("delta", [45, 0, 360, "90", None, 90.0])
def test_bad_rotation_refused(delta):
    _open()
    with pytest.raises(DocumentError) as err:
        pages.rotate([0], delta)
    assert err.value.code == "bad_rotation" and not document.is_modified()


# ---- delete, move ---------------------------------------------------------------------

def test_delete_selection_and_refuse_deleting_all(tmp_path):
    _open()
    with pytest.raises(DocumentError) as err:
        pages.delete([0, 1, 2, 3, 4])
    assert err.value.code == "cannot_delete_all"
    assert _state()[0] == W and not document.is_modified()
    info = pages.delete([1, 3])
    assert info["page_count"] == 3 and info["undo_label"] == "Suppression des pages"
    assert _saved(tmp_path)[0] == ["ambre", "cuivre", "ebene"]
    document.undo()
    assert _state()[0] == W


@pytest.mark.parametrize("moved, before, expected", [
    ([4], 0, ["ebene", "ambre", "bleu", "cuivre", "dune"]),
    ([0], 5, ["bleu", "cuivre", "dune", "ebene", "ambre"]),
    ([0, 2], 4, ["bleu", "dune", "ambre", "cuivre", "ebene"]),
    ([1, 4], 3, ["ambre", "cuivre", "bleu", "ebene", "dune"]),
    ([3, 1], 0, ["bleu", "dune", "ambre", "cuivre", "ebene"]),
])
def test_move_keeps_relative_order(tmp_path, moved, before, expected):
    _open()
    info = pages.move(moved, before)
    assert info["moved"] and info["undo_label"] == "Déplacement des pages"
    assert _saved(tmp_path)[0] == expected
    document.undo()
    assert _state()[0] == W


@pytest.mark.parametrize("moved, before", [([2], 2), ([2], 3), ([1, 2], 1), ([1, 2], 3), ([0], 0)])
def test_move_to_its_own_place_makes_no_operation(moved, before):
    _open()
    info = pages.move(moved, before)
    assert info["moved"] is False and not info["can_undo"] and not info["modified"]


@pytest.mark.parametrize("before", [-1, 6, "1", None])
def test_move_bad_place_refused(before):
    _open()
    with pytest.raises(DocumentError) as err:
        pages.move([0], before)
    assert err.value.code == "bad_pages" and not document.is_modified()


def test_move_uses_one_select(monkeypatch):
    _open()
    calls = []
    original = pymupdf.Document.select
    monkeypatch.setattr(pymupdf.Document, "select", lambda self, order: (calls.append(list(order)), original(self, order))[1])
    pages.move([0, 1], 5)
    assert calls == [[2, 3, 4, 0, 1]]


# ---- insert, merge ------------------------------------------------------------------------

def test_insert_after_the_page_and_undo(tmp_path):
    _open()
    info = pages.insert([(f.source_pdf(), "s.pdf")], None, 1)
    assert info["added"] == 2 and info["undo_label"] == "Insertion d'un PDF"
    assert _saved(tmp_path)[0] == ["ambre", "bleu", "xenon", "yucca", "cuivre", "dune", "ebene"]
    document.undo()
    assert _state()[0] == W


def test_merge_appends_in_the_order_given(tmp_path):
    _open(f.words_pdf(W[:2]))
    info = pages.merge([(f.other_pdf(), "o.pdf"), (f.source_pdf(), "s.pdf")], None)
    assert info["added"] == 3 and info["undo_label"] == "Fusion de PDF"
    assert _saved(tmp_path)[0] == ["ambre", "bleu", "zinc", "xenon", "yucca"]


def test_encrypted_source_asks_its_password():
    _open()
    sources = [(f.other_pdf(), "o.pdf"), (f.encrypted_source_pdf(), "secret.pdf")]
    with pytest.raises(DocumentError) as err:
        pages.merge(sources, None)
    assert (err.value.code, err.value.extra) == ("password_required", {"source": 1, "name": "secret.pdf"})
    with pytest.raises(DocumentError) as err:
        pages.merge(sources, [None, "wrong"])
    assert err.value.code == "wrong_password" and err.value.extra["source"] == 1
    assert _state()[0] == W and not document.is_modified()
    pages.merge(sources, [None, f.PASSWORD])
    assert _state()[0] == W + ["zinc", "xenon", "yucca"]


@pytest.mark.parametrize("data", [f.NOT_PDF, b"", b"%PDF-1.7\n garbage", f.png_image()])
def test_unreadable_source_refused_document_intact(data):
    _open()
    for op in (lambda: pages.merge([(data, "x.pdf")], None), lambda: pages.insert([(data, "x.pdf")], None, 0)):
        with pytest.raises(DocumentError) as err:
            op()
        assert err.value.code == "not_pdf"
    assert _state()[0] == W and not document.is_modified()


def test_insert_bad_place_and_no_source_refused():
    _open()
    for after in (-1, 5, None):
        with pytest.raises(DocumentError):
            pages.insert([(f.source_pdf(), "s.pdf")], None, after)
    with pytest.raises(DocumentError) as err:
        pages.merge([], None)
    assert err.value.code == "no_source" and not document.is_modified()


# ---- extract and files written apart ------------------------------------------------------

def test_extract_writes_selection_in_document_order(tmp_path):
    src = tmp_path / "doc.pdf"
    src.write_bytes(f.words_pdf())
    document.open_path(str(src))
    pages.rotate([3], 90)
    before = document.info()
    out = tmp_path / "part.PDF"
    info = pages.extract([3, 0], str(out))
    assert info["page_count"] == 2
    doc = pymupdf.open(out)
    assert f.page_words(doc) == ["ambre", "dune"] and [p.rotation for p in doc] == [0, 90]
    doc.close()
    after = document.info()
    assert after["modified"] == before["modified"] and after["page_count"] == 5
    assert after["undo_label"] == before["undo_label"]
    assert not [p for p in os.listdir(tmp_path) if p.endswith(".tmp")]


def test_extract_target_rules(tmp_path):
    src = tmp_path / "doc.pdf"
    original = f.words_pdf()
    src.write_bytes(original)
    document.open_path(str(src))
    cases = {
        str(tmp_path / "noext"): "wrong_extension",
        str(tmp_path / "a.png"): "wrong_extension",
        str(tmp_path): "is_directory",
        str(tmp_path / "missing" / "a.pdf"): "folder_not_found",
        str(src): "is_current_document",
        str(tmp_path / "." / "DOC.pdf"): "is_current_document",
        "": "bad_path",
    }
    for path, code in cases.items():
        with pytest.raises(DocumentError) as err:
            pages.extract([0], path, overwrite=True)
        assert err.value.code == code, path
    existing = tmp_path / "exists.pdf"
    existing.write_bytes(b"old")
    with pytest.raises(DocumentError) as err:
        pages.extract([0], str(existing))
    assert err.value.code == "file_exists" and existing.read_bytes() == b"old"
    pages.extract([0], str(existing), overwrite=True)
    assert f.page_words(pymupdf.open(existing)) == ["ambre"]
    assert src.read_bytes() == original


def _short_name(path: str) -> str | None:
    import ctypes

    buf = ctypes.create_unicode_buffer(1024)
    if not ctypes.windll.kernel32.GetShortPathNameW(path, buf, 1024):
        return None
    return buf.value if buf.value.lower() != path.lower() else None


def test_every_spelling_of_the_open_file_is_refused_by_identity(tmp_path):
    """B07: a file written apart never targets the open document, whatever the spelling."""
    src = tmp_path / "document ouvert long.pdf"
    original = f.words_pdf()
    src.write_bytes(original)
    document.open_path(str(src))
    link = tmp_path / "lien.pdf"
    os.link(src, link)
    s = str(src)
    spellings = ["\\\\?\\" + s, "\\\\localhost\\" + s[0] + "$" + s[2:], s.upper(), str(link)]
    short = _short_name(s)
    if short:
        spellings.append(short)
    for path in spellings:
        with pytest.raises(DocumentError) as err:
            pages.extract([0], path, overwrite=True)
        assert err.value.code == "is_current_document", path
    # Word and images write apart by the same rule: a link named .docx or .png is the document.
    os.link(src, tmp_path / "lien.docx")
    os.link(src, tmp_path / "img_p001.png")
    with pytest.raises(DocumentError) as err:
        convert.pdf_to_word(str(tmp_path / "lien.docx"), overwrite=True)
    assert err.value.code == "is_current_document"
    with pytest.raises(DocumentError) as err:
        convert.pdf_to_images([0], str(tmp_path / "img.png"), overwrite=True)
    assert err.value.code == "is_current_document"
    assert src.read_bytes() == original
    assert pages.same_file("\\\\?\\" + s, s) and not pages.same_file(str(tmp_path / "x.pdf"), s)


def test_failed_write_removes_temporary_and_keeps_target(tmp_path):
    target = tmp_path / "keep.pdf"
    target.write_bytes(b"old")

    def broken(tmp):
        with open(tmp, "wb") as fh:
            fh.write(b"half")
        raise OSError("disk full")

    with pytest.raises(DocumentError) as err:
        pages.write_atomic(str(target), broken)
    assert err.value.code == "write_failed"
    assert target.read_bytes() == b"old" and os.listdir(tmp_path) == ["keep.pdf"]


def test_extract_of_an_owner_restricted_document_asks_first(tmp_path):
    """B08: the rule of "Enregistrer" (would_remove_protection, confirm_unprotect)."""
    data = f.words_pdf(encryption=pymupdf.PDF_ENCRYPT_AES_256, owner_pw="o", user_pw="",
                       permissions=pymupdf.PDF_PERM_PRINT)
    document.open_bytes(data, name="r.pdf")
    out = tmp_path / "r_part.pdf"
    with pytest.raises(DocumentError) as err:
        pages.extract([0], str(out))
    assert err.value.code == "would_remove_protection" and err.value.status == 409
    assert os.listdir(tmp_path) == []
    pages.extract([0], str(out), confirm_unprotect=True)
    assert f.page_words(pymupdf.open(out)) == ["ambre"]


def test_extract_of_a_protected_document_stays_protected(tmp_path):
    document.open_bytes(f.encrypted_source_pdf(), name="p.pdf", password=f.PASSWORD)
    out = tmp_path / "p_part.pdf"
    pages.extract([0], str(out))
    doc = pymupdf.open(out)
    assert doc.needs_pass and doc.authenticate(f.PASSWORD)


# ---- images to PDF --------------------------------------------------------------------------

def test_images_to_pdf_one_page_per_image_in_order_with_exif():
    info = convert.images_to_pdf([(f.jpeg_image(orientation=6), "photo.jpg"), (f.png_image(), "b.png")])
    # never written to a file: modified, so opening another document asks first (B02)
    assert info["page_count"] == 2 and info["path"] is None and info["modified"]
    assert info["undo_label"] == "Images vers PDF"
    assert info["name"] == "photo.pdf"
    w0, h0 = info["pages"][0]["width"], info["pages"][0]["height"]
    w1, h1 = info["pages"][1]["width"], info["pages"][1]["height"]
    # 200 x 100 pixels turned by EXIF 6: portrait; the PNG 300 x 200 stays landscape
    assert h0 == pytest.approx(2 * w0) and w1 == pytest.approx(1.5 * h1)
    with document.locked() as doc:
        pix = doc[0].get_pixmap()
        assert pix.pixel(pix.width // 2, 3)[0] > 200  # red (left of the image) is on top
        assert pix.pixel(pix.width // 2, pix.height - 3)[2] > 200
    # undoing the conversion step never leaves a document without its pages
    after = document.undo()
    assert after["page_count"] == 2 and after["name"] == "photo.pdf" and not after["can_undo"]


def test_never_saved_conversion_stays_modified_until_its_first_save(tmp_path):
    """B19: no undo brings a never written document back to "not modified"."""
    convert.images_to_pdf([(f.png_image(), "a.png"), (f.jpeg_image(), "b.jpg")])
    pages.rotate([0], 90)
    pages.delete([1])
    while document.info()["can_undo"]:
        assert document.undo()["modified"]
    assert document.is_modified() and document.info()["page_count"] == 2
    with pytest.raises(DocumentError) as err:
        document.open_bytes(f.words_pdf(), name="other.pdf")
    assert err.value.code == "unsaved_changes"
    # after the first save, the ordinary rule of the core applies again
    document.save(str(tmp_path / "a.pdf"))
    assert not document.is_modified()
    pages.rotate([0], 90)
    assert document.is_modified()
    assert not document.undo()["modified"]
    assert document.redo()["modified"]


def test_exif_orientation_is_applied_by_pymupdf():
    """PyMuPDF reads the Orientation tag itself: no APP1 parsing in convert.py."""
    plain = pymupdf.open(stream=f.jpeg_image())[0].rect
    turned = pymupdf.open(stream=f.jpeg_image(orientation=6))[0].rect
    assert (plain.width, plain.height) == (turned.height, turned.width)


def test_images_to_pdf_asks_before_dropping_changes():
    _open()
    pages.rotate([0], 90)
    with pytest.raises(DocumentError) as err:
        convert.images_to_pdf([(f.png_image(), "a.png")])
    assert err.value.code == "unsaved_changes" and document.info()["name"] == "doc.pdf"
    info = convert.images_to_pdf([(f.png_image(), "a.png")], discard=True)
    assert info["name"] == "a.pdf" and info["page_count"] == 1


def test_a_discard_given_for_one_state_never_drops_a_document_changed_meanwhile(monkeypatch):
    """B22: the discard agreed for X does not hold for Y opened and changed during the conversion."""
    _open()
    pages.rotate([0], 90)
    real = convert._image_page

    def meanwhile(data, name, index):
        # What another request does while the images are converted: open Y, change it.
        document.open_bytes(f.words_pdf(), name="y.pdf", discard=True)
        pages.rotate([0], 90)
        return real(data, name, index)

    monkeypatch.setattr(convert, "_image_page", meanwhile)
    with pytest.raises(DocumentError) as err:
        convert.images_to_pdf([(f.png_image(), "a.png")], discard=True)
    assert err.value.code == "unsaved_changes" and err.value.status == 409
    assert err.value.extra.get("changed") is True
    after = document.info()
    assert after["name"] == "y.pdf" and after["modified"] and after["pages"][0]["rotation"] == 90
    # Asked again for Y, the discard now holds: Y is the state it was given on.
    monkeypatch.setattr(convert, "_image_page", real)
    assert convert.images_to_pdf([(f.png_image(), "a.png")], discard=True)["name"] == "a.pdf"


def test_a_discard_still_holds_for_a_document_left_unchanged_meanwhile():
    _open()
    pages.rotate([0], 90)
    rev = document.info()["revision"]
    info = convert.images_to_pdf([(f.png_image(), "a.png")], discard=True)
    assert info["name"] == "a.pdf" and info["revision"] != rev


@pytest.mark.parametrize("data", [f.NOT_PDF, b"", f.words_pdf(), b"\xff\xd8\xff garbage"])
def test_not_an_image_refused_nothing_opened(data):
    _open()
    with pytest.raises(DocumentError) as err:
        convert.images_to_pdf([(f.png_image(), "a.png"), (data, "x.png")], discard=True)
    assert err.value.code == "not_image" and err.value.extra == {"source": 1, "name": "x.png"}
    assert document.info()["name"] == "doc.pdf" and _state()[0] == W


# ---- PDF to images --------------------------------------------------------------------------

def test_pdf_to_images_names_dpi_and_rotation(tmp_path):
    _open(f.rotated_pdf())
    info = convert.pdf_to_images([0, 1], str(tmp_path / "scan.png"))
    names = [os.path.basename(p) for p in info["files"]]
    assert names == ["scan_p001.png", "scan_p002.png"] and info["count"] == 2
    assert info["folder"] == str(tmp_path)
    straight = pymupdf.Pixmap(str(tmp_path / "scan_p001.png"))
    turned = pymupdf.Pixmap(str(tmp_path / "scan_p002.png"))
    assert abs(straight.width - 595 * 150 / 72) <= 1 and abs(straight.height - 842 * 150 / 72) <= 1
    assert (turned.width, turned.height) == (straight.height, straight.width)
    convert.pdf_to_images(None, str(tmp_path / "low.png"), dpi=72)
    assert sorted(p for p in os.listdir(tmp_path) if p.startswith("low")) == \
        ["low_p001.png", "low_p002.png", "low_p003.png"]
    assert abs(pymupdf.Pixmap(str(tmp_path / "low_p001.png")).width - 595) <= 1
    assert not document.is_modified()


def test_pdf_to_images_checks_every_name_before_writing(tmp_path):
    _open(f.rotated_pdf())
    (tmp_path / "s_p002.png").write_bytes(b"old")
    with pytest.raises(DocumentError) as err:
        convert.pdf_to_images(None, str(tmp_path / "s.png"))
    assert err.value.code == "file_exists" and err.value.extra["path"].endswith("s_p002.png")
    assert sorted(os.listdir(tmp_path)) == ["s_p002.png"]
    convert.pdf_to_images(None, str(tmp_path / "s.png"), overwrite=True)
    assert len(os.listdir(tmp_path)) == 3 and (tmp_path / "s_p002.png").read_bytes() != b"old"
    for path, code in [(str(tmp_path / "s.jpg"), "wrong_extension"), (str(tmp_path), "is_directory")]:
        with pytest.raises(DocumentError) as err:
            convert.pdf_to_images(None, path)
        assert err.value.code == code
    with pytest.raises(DocumentError) as err:
        convert.pdf_to_images(None, str(tmp_path / "s.png"), dpi=96)
    assert err.value.code == "bad_dpi"


def _old_images(tmp_path):
    old = {}
    for n in (1, 2, 3):
        path = tmp_path / f"img_p{n:03d}.png"
        path.write_bytes(b"OLD %d" % n)
        old[path] = path.read_bytes()
    return old


def test_pdf_to_images_render_failure_changes_nothing(tmp_path, monkeypatch):
    """B10: every page is rendered before the first file is replaced."""
    _open()
    old = _old_images(tmp_path)
    real, calls = pymupdf.Page.get_pixmap, []

    def flaky(self, *a, **k):
        calls.append(1)
        if len(calls) == 3:
            raise RuntimeError("render failed")
        return real(self, *a, **k)

    monkeypatch.setattr(pymupdf.Page, "get_pixmap", flaky)
    with pytest.raises(DocumentError) as err:
        convert.pdf_to_images([0, 1, 2], str(tmp_path / "img.png"), overwrite=True)
    assert err.value.code == "write_failed"
    assert all(p.read_bytes() == data for p, data in old.items())
    assert sorted(os.listdir(tmp_path)) == ["img_p001.png", "img_p002.png", "img_p003.png"]


def test_pdf_to_images_replace_failure_puts_back_or_says_what_changed(tmp_path, monkeypatch):
    """B10: a failure while replacing puts every file back; if that fails too, it is said."""
    _open()
    old = _old_images(tmp_path)
    real = os.replace

    def third_fails(src, dst):
        if dst.endswith("img_p003.png") and ".~old-" not in src:
            raise PermissionError("held by another program")
        return real(src, dst)

    monkeypatch.setattr(convert.os, "replace", third_fails)
    with pytest.raises(DocumentError) as err:
        convert.pdf_to_images([0, 1, 2], str(tmp_path / "img.png"), overwrite=True)
    assert err.value.code == "write_failed"
    assert all(p.read_bytes() == data for p, data in old.items())
    assert sorted(os.listdir(tmp_path)) == ["img_p001.png", "img_p002.png", "img_p003.png"]

    def no_way_back(src, dst):
        if dst.endswith("img_p003.png") and ".~old-" not in src:
            raise PermissionError("held by another program")
        if dst.endswith("img_p001.png") and ".~old-" in src:
            raise PermissionError("cannot put back")
        return real(src, dst)

    monkeypatch.setattr(convert.os, "replace", no_way_back)
    with pytest.raises(DocumentError) as err:
        convert.pdf_to_images([0, 1, 2], str(tmp_path / "img.png"), overwrite=True)
    assert err.value.code == "partial_write"
    assert [os.path.basename(p) for p in err.value.extra["replaced"]] == ["img_p001.png"]
    kept = err.value.extra["kept"]
    assert len(kept) == 1 and open(kept[0], "rb").read() == b"OLD 1"
    assert (tmp_path / "img_p001.png").read_bytes() != b"OLD 1"
    assert (tmp_path / "img_p002.png").read_bytes() == b"OLD 2"
    assert (tmp_path / "img_p003.png").read_bytes() == b"OLD 3"


# ---- PDF to Word ------------------------------------------------------------------------------

def test_pdf_to_word_of_the_current_state(tmp_path, caplog):
    import docx

    _open()
    pages.delete([0])
    out = tmp_path / "doc.DOCX"
    with caplog.at_level(logging.INFO):
        info = convert.pdf_to_word(str(out))
    assert info["path"] == str(out)
    text = "\n".join(p.text for p in docx.Document(str(out)).paragraphs)
    assert all(w in text for w in W[1:]) and "ambre" not in text
    assert document.info()["page_count"] == 4 and document.info()["undo_label"] == "Suppression des pages"
    assert os.listdir(tmp_path) == ["doc.DOCX"]
    assert not [r for r in caplog.records if r.levelno >= logging.ERROR]
    for path, code in [(str(tmp_path / "d.pdf"), "wrong_extension"), (str(out), "file_exists")]:
        with pytest.raises(DocumentError) as err:
            convert.pdf_to_word(path)
        assert err.value.code == code


def test_pdf2docx_page_errors_are_not_logged_as_error():
    convert._converter()
    record = logging.LogRecord("root", logging.ERROR, os.path.join("x", "pdf2docx", "converter.py"),
                               1, "Ignore page %d", (1,), None)
    for flt in logging.getLogger().filters:
        flt.filter(record)
    assert record.levelname == "WARNING"


# ---- routes ---------------------------------------------------------------------------------

def test_routes_rotate_delete_move(api):
    _open()
    assert api("/api/pages/rotate", json={"pages": [0], "delta": 90}).json()["pages"][0]["rotation"] == 90
    info = api("/api/pages/rotate", json={"all": True, "delta": -90}).json()
    assert [p["rotation"] for p in info["pages"]] == [0, 270, 270, 270, 270]
    r = api("/api/pages/delete", json={"pages": [0, 1, 2, 3, 4]})
    assert r.status_code == 400 and r.json()["error"] == "cannot_delete_all"
    assert api("/api/pages/move", json={"pages": [4], "before": 0}).json()["moved"] is True
    assert _state()[0] == ["ebene", "ambre", "bleu", "cuivre", "dune"]
    assert api("/api/pages/rotate", json={"pages": "x"}).json()["error"] == "bad_pages"


def test_routes_insert_and_merge_by_bytes_and_by_path(api, tmp_path):
    _open()
    src = tmp_path / "s.pdf"
    src.write_bytes(f.encrypted_source_pdf())
    r = api("/api/pages/insert", json={"paths": [str(src)], "after": 0})
    assert r.status_code == 401 and r.json() == {**r.json(), "error": "password_required", "source": 0, "name": "s.pdf"}
    r = api("/api/pages/insert", json={"paths": [str(src)], "after": 0, "passwords": [f.PASSWORD]})
    assert r.json()["added"] == 2
    files = [("files", ("o.pdf", f.other_pdf(), "application/pdf"))]
    r = api("/api/pages/merge", files=files, data={"options": "{}"})
    assert r.json()["added"] == 1
    assert _state()[0] == ["ambre", "xenon", "yucca", "bleu", "cuivre", "dune", "ebene", "zinc"]
    r = api("/api/pages/merge", files=[("files", ("n.pdf", f.NOT_PDF, "application/pdf"))])
    assert r.json()["error"] == "not_pdf"
    assert api("/api/pages/merge", json={"paths": [str(tmp_path / "none.pdf")]}).json()["error"] == "file_not_found"


def test_routes_extract_and_conversions(api, tmp_path):
    _open()
    r = api("/api/pages/extract", json={"pages": [1], "path": str(tmp_path / "e.pdf")})
    assert r.json()["page_count"] == 1
    r = api("/api/pages/extract", json={"pages": [1], "path": str(tmp_path / "e.pdf")})
    assert r.status_code == 409 and r.json()["error"] == "file_exists"
    r = api("/api/convert/pdf-to-images", json={"all": True, "path": str(tmp_path / "i.png"), "dpi": 72})
    assert r.json()["count"] == 5
    r = api("/api/convert/pdf-to-word", json={"path": str(tmp_path / "w.docx")})
    assert r.status_code == 200 and (tmp_path / "w.docx").is_file()
    files = [("files", ("a.png", f.png_image(), "image/png"))]
    pages.rotate([0], 90)
    r = api("/api/convert/images-to-pdf", files=files, data={"options": "{}"})
    assert r.status_code == 409 and r.json()["error"] == "unsaved_changes"
    r = api("/api/convert/images-to-pdf", files=files, data={"options": '{"discard": true}'})
    assert r.json()["name"] == "a.pdf"


def test_route_discard_holds_only_for_the_revision_it_names(api):
    """B22: the revision the page sends names the state the human agreed to drop."""
    _open()
    pages.rotate([0], 90)
    stale = document.info()["revision"]
    pages.rotate([0], 90)  # changed after the human answered
    files = [("files", ("a.png", f.png_image(), "image/png"))]
    r = api("/api/convert/images-to-pdf", files=files,
            data={"options": '{"discard": true, "revision": %d}' % stale})
    assert r.status_code == 409 and r.json()["error"] == "unsaved_changes" and r.json()["changed"] is True
    assert document.info()["name"] == "doc.pdf"
    now = document.info()["revision"]
    r = api("/api/convert/images-to-pdf", files=files,
            data={"options": '{"discard": true, "revision": %d}' % now})
    assert r.json()["name"] == "a.pdf"


def test_routes_refuse_without_token(make_server):
    server = make_server()
    assert httpx.post(server.url + "/api/pages/rotate", json={"all": True}).status_code == 403


# ---- save after a series of operations (recette 10) ---------------------------------------------

def test_series_of_operations_read_back_after_save_as(tmp_path):
    _open()
    pages.rotate([0, 2], 90)
    pages.move([0], 5)
    pages.insert([(f.source_pdf(), "s.pdf")], None, 0)
    pages.delete([1])
    pages.merge([(f.other_pdf(), "o.pdf")], None)
    words, rotations = _saved(tmp_path, "series.pdf")
    assert words == ["bleu", "yucca", "cuivre", "dune", "ebene", "ambre", "zinc"]
    assert rotations == [0, 0, 90, 0, 0, 90, 0]
    for _ in range(5):
        document.undo()
    assert _state() == (W, [0] * 5)


# ---- memory (recette 11) -----------------------------------------------------------------------

def test_memory_after_ten_operations_on_fifty_scanned_pages(tmp_path):
    psutil = pytest.importorskip("psutil")
    proc = psutil.Process()
    data = f.scanned_pdf(50)
    start = proc.memory_info().rss
    _open(data, "scan.pdf")
    opened = proc.memory_info().rss
    t0 = time.perf_counter()
    ops = [lambda: pages.rotate(None, 90), lambda: pages.move([0], 50), lambda: pages.rotate([3], -90),
           lambda: pages.delete([10]), lambda: pages.move([1, 2], 40), lambda: pages.rotate(None, 180),
           lambda: pages.insert([(f.source_pdf(), "s.pdf")], None, 0), lambda: pages.delete([0]),
           lambda: pages.move([5], 0), lambda: pages.rotate([0, 1], 90)]
    for op in ops:
        op()
    elapsed = time.perf_counter() - t0
    with document.locked() as doc:
        snapshot = len(doc.tobytes())
    after = proc.memory_info().rss
    print(f"MEMORY e02: file {len(data) / 1e6:.1f} MB, snapshot {snapshot / 1e6:.1f} MB, "
          f"rss before open {start / 1e6:.0f} MB, after open {opened / 1e6:.0f} MB, "
          f"after 10 operations {after / 1e6:.0f} MB, 10 operations in {elapsed:.1f} s")
    assert document.info()["can_undo"]

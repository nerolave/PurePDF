"""Step 48, « Signature gardée »: the store and the routes of app/routes/signature_gardee.py.

The signature kept lives in the folder of the preferences (EDITEUR_PDF_PREFERENCES points it to
a folder of the test, never the real one): an image and a small JSON (kind, last size in points).
Kept, read back, resized, forgotten (both files removed); sizes bounded; what is not an image is
refused by the checks of the engine (not_png, unknown_image), nothing written; a missing, empty
or damaged store reads as nothing kept; a store that cannot be written says so in a coded refusal.
« Signer et dater » writes the signature and the date under it as one operation: one undo
removes both. No refusal quotes the name typed.
"""

from __future__ import annotations

import base64
import json

import httpx
import pymupdf
import pytest

from app.engine import document, overlay
from app.routes import signature_gardee


def _png(alpha=True, color=(200, 30, 30)) -> bytes:
    """A small PNG built here: a coloured band on a transparent background (opaque without alpha)."""
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 60, 20), alpha)
    pix.set_rect(pix.irect, (255, 255, 255, 0) if alpha else (255, 255, 255))
    pix.set_rect(pymupdf.IRect(5, 8, 55, 12), (*color, 255) if alpha else color)
    return pix.tobytes("png")


def _url(data: bytes) -> str:
    return "data:image/png;base64," + base64.b64encode(data).decode("ascii")


def _pdf() -> bytes:
    doc = pymupdf.open()
    doc.new_page(width=595, height=842)
    return doc.tobytes()


@pytest.fixture
def folder(tmp_path, monkeypatch):
    target = tmp_path / "prefs" / "preferences.json"
    monkeypatch.setenv("EDITEUR_PDF_PREFERENCES", str(target))
    return target.parent


@pytest.fixture
def api(make_server, folder):
    server = make_server()

    def call(method, path="", body=None):
        kwargs = {"timeout": 10, "headers": server.headers()}
        if body is not None:
            kwargs["json"] = body
        return httpx.request(method, server.url + "/api/signature-gardee" + path, **kwargs)

    call.server = server
    return call


def _files(folder):
    # the lock files <name>.lock (B16) stay and carry no data: only the files of data count
    return sorted(p.name for p in folder.iterdir() if p.suffix != ".lock") if folder.is_dir() else []


def test_store_is_in_the_folder_of_the_preferences(folder):
    assert signature_gardee.folder() == folder
    assert signature_gardee.json_path() == folder / "signature_gardee.json"
    assert signature_gardee.image_path("png") == folder / "signature_gardee.png"


def test_nothing_kept_at_first(api, folder):
    r = api("GET")
    assert r.status_code == 200 and r.json() == {"signature": None}
    assert _files(folder) == []  # a read writes nothing


def test_the_box_is_never_stored(api, folder):
    # the state of « Garder cette signature » is not a preference: no route keeps it ticked
    assert api("PUT", "/garder", {"keep": True}).status_code in (404, 405)
    assert api("POST", "/garder", {"keep": True}).status_code in (404, 405)
    assert _files(folder) == []


def test_a_drawing_is_kept_read_back_resized_and_forgotten(api, folder):
    png = _png()
    r = api("POST", "", {"kind": "draw", "width": 150.5, "height": 50, "png": _url(png)})
    assert r.status_code == 200, r.text
    kept = r.json()
    assert kept["signature"] == {"kind": "draw", "format": "png", "width": 150.5, "height": 50.0, "image": _url(png)}
    assert _files(folder) == ["signature_gardee.json", "signature_gardee.png"]
    assert (folder / "signature_gardee.png").read_bytes() == png
    stored = json.loads((folder / "signature_gardee.json").read_text(encoding="utf-8"))
    assert stored == {"kind": "draw", "width": 150.5, "height": 50.0, "format": "png"}
    assert api("GET").json() == kept  # read back, as after a restart

    r = api("POST", "/taille", {"width": 90, "height": 30})
    assert r.status_code == 200 and (r.json()["signature"]["width"], r.json()["signature"]["height"]) == (90.0, 30.0)

    r = api("DELETE")
    assert r.status_code == 200 and r.json() == {"signature": None}
    assert _files(folder) == []  # both files removed at once
    assert api("GET").json() == {"signature": None}
    assert api("POST", "/taille", {"width": 90, "height": 30}).status_code == 404


def test_a_typed_name_keeps_its_text_font_and_colour(api, folder):
    body = {"kind": "typed", "width": 120, "height": 40, "png": _url(_png()), "text": "Jeanne Martin",
            "font": "win:segoesc.ttf", "color": "#1B2F6B"}
    r = api("POST", "", body)
    assert r.status_code == 200, r.text
    s = r.json()["signature"]
    assert (s["kind"], s["text"], s["font"], s["color"]) == ("typed", "Jeanne Martin", "win:segoesc.ttf", "#1b2f6b")
    for change in ({"text": ""}, {"text": "a" * 121}, {"text": "a\nb"}, {"font": ""}, {"font": 3}, {"color": "red"}):
        r = api("POST", "", {**body, **change})
        assert r.status_code == 422 and r.json()["error"] == "signature_gardee_bad_request", change
        assert "Jeanne" not in r.text
    assert api("GET").json()["signature"]["text"] == "Jeanne Martin"  # a refusal keeps the one before


def test_an_image_file_is_kept_from_the_image_held_by_the_engine(api, folder):
    # a JPEG built here, held as « Choisir une image » holds it (same process: the engine itself)
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 40, 20), False)
    pix.clear_with(230)
    jpeg = pix.tobytes("jpeg")
    held = overlay.load_image(jpeg)
    try:
        r = api("POST", "", {"kind": "image", "width": 80, "height": 40, "image": held["id"]})
        assert r.status_code == 200, r.text
        assert r.json()["signature"]["format"] == "jpeg"
        assert _files(folder) == ["signature_gardee.jpg", "signature_gardee.json"]
        assert (folder / "signature_gardee.jpg").read_bytes() == jpeg
        # a drawing kept after it is added beside it (step 79): the first files stay as they are
        assert api("POST", "", {"kind": "draw", "width": 80, "height": 40, "png": _url(_png())}).status_code == 200
        assert (folder / "signature_gardee.jpg").read_bytes() == jpeg
        assert len(api("GET", "/liste").json()["signatures"]) == 2
    finally:
        overlay.release_image(held["id"])


@pytest.mark.parametrize("width, height", [(0, 10), (10, 0.5), (14401, 10), (10, 1e9), (-5, 10), ("10", 10),
                                           (None, 10), (True, 10), (float("nan"), 10)])
def test_sizes_are_bounded(api, folder, width, height):
    body = {"kind": "draw", "width": width, "height": height, "png": _url(_png())}
    raw = json.dumps(body)  # NaN goes as the page would never send it, refused all the same
    r = httpx.post(api.server.url + "/api/signature-gardee", content=raw, timeout=10,
                   headers={**api.server.headers(), "Content-Type": "application/json"})
    assert r.status_code in (400, 422) and r.status_code != 500, r.text
    assert _files(folder) == []


@pytest.mark.parametrize("png, code", [
    ("data:image/png;base64," + base64.b64encode(b"this is not an image at all").decode(), "not_png"),
    ("data:image/png;base64,@@@", "not_png"),
    ("data:text/plain;base64,QUJD", "not_png"),
    (_url(b"\x89PNG\r\n\x1a\n" + b"\x00" * 40), "not_image"),
    (_url(_png(alpha=False)), "not_transparent"),
    (12, "invalid_input"),
])
def test_what_is_not_an_image_is_refused_by_the_checks_of_the_engine(api, folder, png, code):
    r = api("POST", "", {"kind": "draw", "width": 100, "height": 30, "png": png})
    assert r.status_code == 400 and r.json()["error"] == code, r.text
    assert _files(folder) == []


def test_bad_requests_never_500_and_write_nothing(api, folder):
    for body in ([], "x", {"kind": "photo", "width": 10, "height": 10},
                 {"kind": "image", "width": 10, "height": 10, "image": "nope"},
                 {"kind": "image", "width": 10, "height": 10}):
        r = api("POST", "", body)
        assert r.status_code in (400, 422), (body, r.text)
    assert _files(folder) == []
    r = httpx.get(api.server.url + "/api/signature-gardee", timeout=10)  # no token
    assert r.status_code in (401, 403)


@pytest.mark.parametrize("content", [b"", b"{broken", b"[1, 2]", b"null", b'"text"', b"\xff\xfe\x00",
                                     b'{"kind": "draw", "format": "png", "width": "big", "height": 30}',
                                     b'{"kind": "photo", "format": "png", "width": 100, "height": 30}',
                                     b'{"kind": "typed", "format": "png", "width": 100, "height": 30, "text": 5}',
                                     b"[" * 100000], ids=lambda c: c[:24].decode("latin-1"))
def test_a_missing_empty_or_damaged_json_reads_as_nothing_kept(api, folder, content):
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "signature_gardee.png").write_bytes(_png())
    (folder / "signature_gardee.json").write_bytes(content)
    r = api("GET")
    assert r.status_code == 200 and r.json() == {"signature": None}
    # a new signature is kept over it, and forgotten
    assert api("POST", "", {"kind": "draw", "width": 100, "height": 30, "png": _url(_png())}).json()["signature"]
    assert api("DELETE").status_code == 200 and _files(folder) == []


def test_a_missing_or_unreadable_image_reads_as_nothing_kept(api, folder):
    api("POST", "", {"kind": "draw", "width": 100, "height": 30, "png": _url(_png())})
    (folder / "signature_gardee.png").write_bytes(b"not a png")
    assert api("GET").json()["signature"] is None
    (folder / "signature_gardee.png").write_bytes(b"")
    assert api("GET").json()["signature"] is None
    (folder / "signature_gardee.png").unlink()
    assert api("GET").json()["signature"] is None
    assert api("DELETE").status_code == 200 and _files(folder) == []


def test_a_store_that_cannot_be_written_is_a_coded_refusal(api, folder):
    # the folder of the preferences is a file: nothing can be written in it
    folder.parent.mkdir(parents=True, exist_ok=True)
    folder.write_bytes(b"a file, not a folder")
    r = api("POST", "", {"kind": "typed", "width": 100, "height": 30, "png": _url(_png()),
                         "text": "Jeanne Martin", "font": "win:segoesc.ttf", "color": "#000000"})
    assert r.status_code == 422 and r.json()["error"] == "signature_gardee_write_failed", r.text
    assert "Jeanne" not in r.text
    assert api("GET").json() == {"signature": None}


# ---- « Signer et dater » ------------------------------------------------------------------

DATE = {"x": 100, "y": 160, "size": 10, "text": "29/11/2026"}


def _sign_and_date(api, signature, date=DATE, page=0):
    return api("POST", "/signer-et-dater", {"page": page, "signature": signature, "date": date})


def test_sign_and_date_writes_both_as_one_operation_undone_at_once(api):
    document.open_bytes(_pdf(), name="contrat.pdf")
    r = _sign_and_date(api, {"kind": "draw", "rect": [100, 100, 220, 150], "png": _url(_png())})
    assert r.status_code == 200, r.text
    info = r.json()
    assert info["undo_label"] == "Signature et date" and info["can_undo"] is True
    with document.locked() as doc:
        page = doc[0]
        assert "29/11/2026" in page.get_text()
        assert len(page.get_images()) == 1
        (rect,) = page.get_image_rects(page.get_images()[0][0])
        assert abs(rect.x0 - 100) < 0.5 and abs(rect.y1 - 150) < 0.5
        words = [w for w in page.get_text("words") if w[4] == "29/11/2026"]
        assert words and words[0][1] >= 150 - 0.5  # the date under the signature
    after = document.undo()
    assert after["can_undo"] is False  # one undo removes both
    with document.locked() as doc:
        assert doc[0].get_text().strip() == "" and doc[0].get_images() == []


def test_sign_and_date_with_an_image_and_a_typed_name(api):
    document.open_bytes(_pdf(), name="contrat.pdf")
    held = overlay.load_image(_png())
    r = _sign_and_date(api, {"kind": "image", "rect": [100, 100, 220, 150], "image": held["id"]})
    assert r.status_code == 200, r.text
    with pytest.raises(Exception):
        overlay.held_image(held["id"])  # released once written, as /api/overlay/image does
    fonts = overlay.handwriting_fonts()
    if fonts:
        r = _sign_and_date(api, {"kind": "typed", "x": 100, "y": 300, "text": "Jeanne Martin", "font": fonts[0]["id"],
                                 "size": 20, "color": "#1b2f6b"}, {**DATE, "y": 330})
        assert r.status_code == 200, r.text
        with document.locked() as doc:
            text = doc[0].get_text()
        assert "Jeanne Martin" in text and text.count("29/11/2026") == 2


@pytest.mark.parametrize("change", [
    {"date": {**DATE, "text": "31/02/2026"}}, {"date": {**DATE, "text": "2026-11-29"}},
    {"date": {**DATE, "text": "29/11/2026 Paris"}}, {"date": {**DATE, "text": 29112026}},
    {"date": {**DATE, "size": 500}}, {"date": {**DATE, "x": 9000}}, {"date": None}, {"signature": None},
    {"signature": {"kind": "draw", "rect": [100, 100, 220, 150], "png": _url(_png(alpha=False))}},
    {"signature": {"kind": "draw", "rect": [100, 100, 9000, 150], "png": _url(_png())}},
    {"signature": {"kind": "photo"}}, {"page": 7},
])
def test_sign_and_date_refused_writes_nothing(api, change):
    document.open_bytes(_pdf(), name="contrat.pdf")
    body = {"page": 0, "signature": {"kind": "draw", "rect": [100, 100, 220, 150], "png": _url(_png())},
            "date": DATE, **change}
    r = api("POST", "/signer-et-dater", body)
    assert r.status_code in (400, 404, 422), r.text
    assert document.info()["can_undo"] is False


def test_sign_and_date_never_quotes_the_name_typed(api):
    document.open_bytes(_pdf(), name="contrat.pdf")
    fonts = overlay.handwriting_fonts()
    if not fonts:
        pytest.skip("no handwriting font installed")
    r = _sign_and_date(api, {"kind": "typed", "x": 100, "y": 100, "text": "Jeanne 中文", "font": fonts[0]["id"],
                             "size": 20, "color": "#000000"})
    assert r.status_code in (400, 422), r.text
    assert r.json()["error"] == "signature_gardee_unwritable"
    assert "Jeanne" not in r.text and "\\u4e2d" not in r.text and "中" not in r.text


def test_sign_and_date_without_a_document(api):
    r = _sign_and_date(api, {"kind": "draw", "rect": [100, 100, 220, 150], "png": _url(_png())})
    assert r.status_code in (400, 404, 409, 422) and r.status_code != 500, r.text

"""Step 96, the date written by hand: its store and its routes (app/routes/signature_gardee.py).

It has its own two files, with the day it was written; one replaces the other; « Oublier » removes them; a
damaged store reads as nothing kept. The signatures kept before stay untouched, and the version 1.42 (its real
code, tests/fixtures/e79_signature_gardee_1_42.py) never takes the date for a signature. Laid on a page, it is
an image with a transparent background, one operation. The date typed by the computer is gone.
"""

from __future__ import annotations

import base64
import json

import httpx
import pymupdf
import pytest

from app.engine import document
from fixtures import e79_signature_gardee_1_42 as before

FILES = ["date_manuscrite.json", "date_manuscrite.png"]
SIGNATURE = ["signature_gardee.json", "signature_gardee.png"]


def _png(shade=200, alpha=True) -> bytes:
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 60, 20), alpha)
    pix.set_rect(pix.irect, (255, 255, 255, 0) if alpha else (255, 255, 255))
    pix.set_rect(pymupdf.IRect(5, 8, 55, 12), (shade, 30, 30, 255) if alpha else (shade, 30, 30))
    return pix.tobytes("png")


def _url(data: bytes) -> str:
    return "data:image/png;base64," + base64.b64encode(data).decode("ascii")


def _date(**change) -> dict:
    return {"day": "2026-12-22", "width": 90, "height": 30, "png": _url(_png()), **change}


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
    return call


def _files(folder):
    return sorted(p.name for p in folder.iterdir() if p.suffix != ".lock") if folder.is_dir() else []


def _open():
    doc = pymupdf.open()
    doc.new_page(width=595, height=842)
    document.open_bytes(doc.tobytes(), name="contrat.pdf")


def test_kept_resized_replaced_then_forgotten(api, folder):
    assert api("GET", "/date").json() == {"date": None}
    kept = api("POST", "/date", _date()).json()["date"]
    assert kept == {"day": "2026-12-22", "width": 90, "height": 30, "image": _url(_png())}
    assert _files(folder) == FILES
    assert api("POST", "/date/taille", {"width": 45, "height": 15}).json()["date"] == {**kept, "width": 45, "height": 15}
    assert api("POST", "/date", _date(day="2026-12-23", png=_url(_png(90)))).json()["date"]["day"] == "2026-12-23"
    assert api("GET", "/date").json()["date"]["image"] == _url(_png(90)) and _files(folder) == FILES
    assert api("DELETE", "/date").json() == {"date": None} and _files(folder) == []
    assert api("DELETE", "/date").status_code == 200
    r = api("POST", "/date/taille", {"width": 45, "height": 15})
    assert (r.status_code, r.json()["error"]) == (404, "signature_gardee_none")


@pytest.mark.parametrize("change", [
    {"day": "2026-02-30"}, {"day": "22/12/2026"}, {"day": None}, {"day": 20261222}, {"day": "2026-12-22T10"},
    {"width": 0}, {"height": True}, {"png": _url(_png(alpha=False))}, {"png": "x"}, {"png": None}])
def test_a_refused_date_keeps_the_old_one(api, folder, change):
    api("POST", "/date", _date())
    r = api("POST", "/date", _date(**{"png": _url(_png(90)), **change}))
    assert r.status_code in (400, 422), r.text
    assert api("GET", "/date").json()["date"]["image"] == _url(_png())


@pytest.mark.parametrize("damage", [b"", b"[1]", b'{"format": "png", "width": 90, "height": 30}', b"\xff\xfe", None])
def test_a_damaged_store_reads_as_nothing_kept(api, folder, damage):
    api("POST", "/date", _date())
    if damage is None:
        (folder / FILES[1]).write_bytes(b"not a png")
    else:
        (folder / FILES[0]).write_bytes(damage)
    assert api("GET", "/date").json() == {"date": None}
    assert api("POST", "/date", _date()).json()["date"]["day"] == "2026-12-22"


def test_the_signatures_and_the_date_never_touch_each_other_but_forget_all(api, folder):
    signature = {"kind": "draw", "width": 100, "height": 40, "png": _url(_png(10))}
    api("POST", "", signature)
    was = {name: (folder / name).read_bytes() for name in SIGNATURE}
    api("POST", "/date", _date())
    assert {name: (folder / name).read_bytes() for name in SIGNATURE} == was
    assert len(api("GET", "/liste").json()["signatures"]) == 1
    api("DELETE", "/premiere")
    assert _files(folder) == FILES
    api("POST", "", signature)
    assert api("DELETE").status_code == 200 and _files(folder) == []


def test_the_version_before_reads_its_signatures_and_never_the_date(api, folder):
    api("POST", "/date", _date())
    assert before.state() == {"signature": None}
    api("POST", "", {"kind": "draw", "width": 100, "height": 40, "png": _url(_png(10))})
    assert before.state()["signature"]["image"] == _url(_png(10))
    before.forget()
    assert _files(folder) == FILES  # unknown to it


def test_laid_transparent_as_one_operation(api):
    _open()
    r = api("POST", "/date/poser", {"page": 0, "rect": [100, 100, 190, 130], "png": _url(_png())})
    assert r.status_code == 200 and r.json()["undo_label"] == "Ajout d'une date manuscrite", r.text
    with document.locked() as doc:
        (info,) = doc[0].get_images()
        (rect,) = doc[0].get_image_rects(info[0])
        assert info[1] > 0 and abs(rect.x0 - 100) < 0.5 and abs(rect.y1 - 130) < 0.5
        assert doc[0].get_text().strip() == ""
    assert document.undo()["can_undo"] is False


@pytest.mark.parametrize("change", [{"rect": [100, 100, 9000, 130]}, {"rect": None}, {"png": _url(_png(alpha=False))},
                                    {"page": 7}, {"page": None}])
def test_a_refused_laying_writes_nothing(api, change):
    _open()
    r = api("POST", "/date/poser", {"page": 0, "rect": [100, 100, 190, 130], "png": _url(_png()), **change})
    assert r.status_code in (400, 404, 422), r.text
    assert document.info()["can_undo"] is False


def test_the_date_typed_by_the_computer_is_gone(api):
    _open()
    r = api("POST", "/signer-et-dater", {"page": 0, "signature": {}, "date": {}})
    assert r.status_code in (404, 405)


def test_a_store_that_cannot_be_written_is_a_coded_refusal(api, folder):
    folder.parent.mkdir(parents=True, exist_ok=True)
    folder.write_bytes(b"a file, not a folder")
    r = api("POST", "/date", _date())
    assert r.status_code == 422 and r.json()["error"] == "signature_gardee_write_failed", r.text
    assert json.loads(api("GET", "/date").text) == {"date": None}

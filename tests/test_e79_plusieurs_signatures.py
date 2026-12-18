"""Step 79, several kept signatures: the store and the routes of app/routes/signature_gardee.py.

The first signature keeps the files and the format of step 48 (signature_gardee.json and its image); the
others live in signatures_gardees.json and one image each, so a version before this step still reads,
resizes, replaces or forgets the first one, and loses none of the others. Recipe points held here: an added
signature replaces no other, each one is renamed and forgotten alone (2), the kept one of before is the first
of the list and the version before finds it again (5), the last used comes first (6), no name, text nor image
in a log, an address or a refusal (7). A damaged one is left out alone; a store that cannot be read now, or
written, loses nothing.

tests/fixtures/e79_signature_gardee_1_42.py is app/routes/signature_gardee.py of the version 1.42 (commit
dd98d76), copied whole: the real code of the version before, run on the same folder.
"""

from __future__ import annotations

import base64
import json
import logging
import os
import re
import stat
from pathlib import Path

import httpx
import pymupdf
import pytest

from app.engine import overlay
from app.engine.document import DocumentError
from app.routes import signature_gardee
from fixtures import e79_signature_gardee_1_42 as before

ROUTE = "/api/signature-gardee"
FIRST_FILES = ["signature_gardee.json", "signature_gardee.png"]


def _png(shade: int) -> bytes:
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 60, 20), True)
    pix.set_rect(pix.irect, (255, 255, 255, 0))
    pix.set_rect(pymupdf.IRect(5, 8, 55, 12), (shade, 30, 30, 255))
    return pix.tobytes("png")


def _url(data: bytes) -> str:
    return "data:image/png;base64," + base64.b64encode(data).decode("ascii")


@pytest.fixture
def folder(tmp_path, monkeypatch):
    target = tmp_path / "prefs" / "preferences.json"
    monkeypatch.setenv("EDITEUR_PDF_PREFERENCES", str(target))
    return target.parent


@pytest.fixture
def api(make_server, folder):
    server = make_server()

    def call(method, path="", body=None, status=200):
        r = httpx.request(method, server.url + "/api/signature-gardee" + path, headers=server.headers(),
                          timeout=20, **({} if body is None else {"json": body}))
        assert r.status_code == status, r.text
        return r.json()

    return call


def _files(folder):
    return sorted(p.name for p in folder.iterdir() if p.suffix != ".lock")


def _add(api, shade, **more):
    return api("POST", "", {"kind": "draw", "width": 100, "height": 30, "png": _url(_png(shade)), **more})["signature"]


def _list(api):
    return api("GET", "/liste")["signatures"]


def _names(api):
    return [s["name"] for s in _list(api)]


def test_an_added_signature_replaces_no_other_and_comes_first(api, folder):
    alone = _add(api, 10)
    assert set(alone) == {"kind", "format", "width", "height", "image"}  # alone: the answer of step 48
    assert _files(folder) == FIRST_FILES
    first = {name: (folder / name).read_bytes() for name in FIRST_FILES}

    second, third = _add(api, 20), _add(api, 30, name="  Pour l'école ")
    assert re.fullmatch("[0-9a-f]{8}", second["id"]) and second["name"] == "Signature 2"
    assert third["name"] == "Pour l'école" and third["image"] == _url(_png(30))
    assert {name: (folder / name).read_bytes() for name in FIRST_FILES} == first  # untouched
    assert _files(folder) == sorted([*FIRST_FILES, "signatures_gardees.json",
                                     *(f"signatures_gardees-{s['id']}.png" for s in (second, third))])
    kept = _list(api)
    assert [s["id"] for s in kept] == [third["id"], second["id"], "premiere"]  # the last used first
    assert [s["image"] for s in kept] == [_url(_png(n)) for n in (30, 20, 10)]
    assert kept[2]["name"] == "Signature 1" and "used" not in kept[0]
    assert api("GET")["signature"] == kept[0]


def test_each_one_is_renamed_and_forgotten_alone(api, folder):
    _add(api, 10)
    second, third = _add(api, 20), _add(api, 30)
    assert api("PUT", "/premiere/nom", {"name": "Moi"})["signature"]["name"] == "Moi"
    assert api("PUT", f"/{second['id']}/nom", {"name": "Initiales"})["signature"]["name"] == "Initiales"
    assert _names(api) == ["Signature 3", "Initiales", "Moi"]  # a name is no use: the order stays
    api("DELETE", "/" + second["id"])
    assert _names(api) == ["Signature 3", "Moi"]
    assert f"signatures_gardees-{second['id']}.png" not in _files(folder)
    assert _add(api, 40)["name"] == "Signature 1"  # the smallest number free
    for name in ("", "   ", "a" * 41, "a\nb", "a​b", 5, None):
        refused = api("PUT", f"/{third['id']}/nom", {"name": name}, 422)
        assert refused["error"] == "signature_gardee_bad_request", name
    assert _names(api) == ["Signature 1", "Signature 3", "Moi"]
    for method, path, body in (("DELETE", "/deadbeef", None), ("PUT", "/deadbeef/nom", {"name": "x"}),
                               ("POST", "/taille", {"id": "deadbeef", "width": 9, "height": 9}),
                               ("DELETE", "/" + second["id"], None)):
        assert api(method, path, body, 404)["error"] == "signature_gardee_none"


def test_the_last_used_is_proposed_first(api, folder):
    _add(api, 10)
    second, third = _add(api, 20), _add(api, 30)
    used = api("POST", "/taille", {"id": "premiere", "width": 55, "height": 20})["signature"]
    assert (used["id"], used["width"], used["height"]) == ("premiere", 55.0, 20.0)
    assert [s["id"] for s in _list(api)] == ["premiere", third["id"], second["id"]]
    assert api("GET")["signature"]["id"] == "premiere"
    api("POST", "/taille", {"id": second["id"], "width": 70, "height": 25})
    assert [(s["id"], s["width"]) for s in _list(api)] == [(second["id"], 70.0), ("premiere", 55.0), (third["id"], 100.0)]
    api("POST", "/taille", {"width": 71, "height": 26})  # no id: the proposed one
    assert [s["width"] for s in _list(api)] == [71.0, 55.0, 100.0]
    stored = json.loads((folder / "signature_gardee.json").read_text(encoding="utf-8"))
    assert stored["used"] == 3  # a counter, never the clock


def test_the_signature_of_the_version_before_is_the_first_of_the_list(api, folder):
    before.keep({"kind": "draw", "width": 120, "height": 40, "png": _url(_png(10))})
    kept = _list(api)
    assert len(kept) == 1 and (kept[0]["id"], kept[0]["name"], kept[0]["width"]) == ("premiere", "Signature 1", 120.0)
    assert api("GET") == before.state()  # the same answer
    _add(api, 20)
    assert before.state()["signature"]["image"] == _url(_png(10))  # still found by the version before


def test_the_version_before_changes_the_first_one_only(api, folder):
    _add(api, 10, name="Moi")
    second = _add(api, 20)
    before.set_size({"width": 44, "height": 22})
    mine = _list(api)[1]
    assert (mine["name"], mine["width"]) == ("Moi", 44.0)  # the keys it does not know stay
    before.keep({"kind": "draw", "width": 80, "height": 30, "png": _url(_png(99))})  # replaced, its way
    assert [s["image"] for s in _list(api)] == [second["image"], _url(_png(99))]
    before.forget()
    assert [s["id"] for s in _list(api)] == [second["id"]]  # the others stay read
    assert api("GET")["signature"]["id"] == second["id"]
    third = _add(api, 30)  # in the free place, which the version before reads
    assert before.state()["signature"]["image"] == third["image"]
    assert [s["id"] for s in _list(api)] == [third["id"], second["id"]]


def test_the_first_one_forgotten_the_last_used_takes_its_place(api, folder):
    _add(api, 10)
    second, third = _add(api, 20, name="Deux"), _add(api, 30)
    api("POST", "/taille", {"id": second["id"], "width": 66, "height": 22})
    api("DELETE", "/premiere")
    assert [(s["id"], s["name"]) for s in _list(api)] == [(second["id"], "Deux"), (third["id"], "Signature 2")]
    seen = before.state()["signature"]
    assert (seen["image"], seen["width"]) == (second["image"], 66.0)
    assert f"signatures_gardees-{second['id']}.png" not in _files(folder)  # moved, not copied
    api("DELETE", "/" + second["id"])
    assert _files(folder) == FIRST_FILES  # one left: no list any more
    api("DELETE", "/" + third["id"])
    assert _files(folder) == [] and _list(api) == []


def test_the_first_one_forgotten_takes_its_image_away_whatever_the_format(api, folder):
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 40, 20), False)
    pix.clear_with(230)
    held = overlay.load_image(pix.tobytes("jpeg"))
    try:
        api("POST", "", {"kind": "image", "width": 80, "height": 40, "image": held["id"]})
    finally:
        overlay.release_image(held["id"])
    _add(api, 20)
    api("DELETE", "/premiere")
    assert _files(folder) == FIRST_FILES


def test_a_stop_between_the_two_writes_of_a_promotion_shows_nothing_twice(api, folder, monkeypatch):
    _add(api, 10)
    second = _add(api, 20)
    real = signature_gardee._save_others

    def stopped(items):
        raise DocumentError("signature_gardee_write_failed", "stopped here", status=422)

    monkeypatch.setattr(signature_gardee, "_save_others", stopped)
    api("DELETE", "/premiere")
    monkeypatch.setattr(signature_gardee, "_save_others", real)
    assert f"signatures_gardees-{second['id']}.png" in _files(folder)  # the decor: in both places
    assert [s["id"] for s in _list(api)] == [second["id"]]
    api("DELETE", "/" + second["id"])  # forgotten in both
    assert _list(api) == [] and _files(folder) == []


@pytest.mark.parametrize("damage", [
    {"kind": "photo"}, {"width": "big"}, {"format": []}, {"kind": "typed", "text": 5}, {"id": "../../x"}, {"id": 7},
    "not an object", None, "no image", "not an image", "huge image"], ids=str)
def test_a_damaged_one_is_left_out_alone(api, folder, damage):
    _add(api, 10)
    second, third = _add(api, 20), _add(api, 30)
    path = folder / "signatures_gardees.json"
    image = folder / f"signatures_gardees-{second['id']}.png"
    if isinstance(damage, str) and "image" in damage:
        if damage == "no image":
            image.unlink()
        elif damage == "not an image":
            image.write_bytes(b"not a png")
        else:
            with open(image, "r+b") as handle:
                handle.truncate(overlay.MAX_IMAGE_BYTES + 1)
    else:
        data = json.loads(path.read_text(encoding="utf-8"))
        data["signatures"][0] = {**data["signatures"][0], **damage} if isinstance(damage, dict) else damage
        path.write_text(json.dumps(data), encoding="utf-8")
    assert [s["id"] for s in _list(api)] == [third["id"], "premiere"]
    assert api("PUT", f"/{third['id']}/nom", {"name": "Trois"})["signature"]["name"] == "Trois"
    _add(api, 40)
    assert len(_list(api)) == 3


@pytest.mark.parametrize("content", [b"", b"{broken", b"[]", b'{"signatures": 5}', b"\xff\xfe", b"[" * 100000],
                         ids=lambda c: repr(c[:12]))
def test_a_damaged_list_leaves_the_first_one(api, folder, content):
    _add(api, 10)
    _add(api, 20)
    (folder / "signatures_gardees.json").write_bytes(content)
    assert [s["id"] for s in _list(api)] == ["premiere"]
    _add(api, 30)
    assert len(_list(api)) == 2


@pytest.mark.parametrize("busy", ["signatures_gardees.json", "signature_gardee.json"])
def test_a_store_that_cannot_be_read_now_refuses_the_writes_and_loses_nothing(api, folder, monkeypatch, busy):
    _add(api, 10)
    second, _third = _add(api, 20), _add(api, 30)
    kept, files = _list(api), {p.name: p.read_bytes() for p in folder.iterdir()}
    real = Path.read_bytes

    def held(self):
        if self.name == busy:
            raise PermissionError(13, "held by another program")
        return real(self)

    monkeypatch.setattr(Path, "read_bytes", held)
    api("GET")  # a read shows what it can
    for method, path, body in (
            ("POST", "", {"kind": "draw", "width": 10, "height": 10, "png": _url(_png(40))}),
            ("POST", "/taille", {"id": second["id"], "width": 10, "height": 10}),
            ("PUT", f"/{second['id']}/nom", {"name": "x"}), ("DELETE", "/" + second["id"], None),
            ("DELETE", "/premiere", None)):
        assert api(method, path, body, 422)["error"] == "signature_gardee_write_failed", (method, path)
    monkeypatch.setattr(Path, "read_bytes", real)
    assert {p.name: p.read_bytes() for p in folder.iterdir()} == files and _list(api) == kept


@pytest.mark.parametrize("locked, call", [
    ("signatures_gardees.json", ("POST", "", {"kind": "draw", "width": 10, "height": 10, "png": _url(_png(40))})),
    ("signature_gardee.json", ("DELETE", "/premiere", None)),
])
def test_a_refused_write_leaves_every_signature_whole(api, folder, locked, call):
    _add(api, 10)
    _add(api, 20)
    kept, files = _list(api), _files(folder)
    os.chmod(folder / locked, stat.S_IREAD)
    try:
        assert api(*call, 422)["error"] == "signature_gardee_write_failed"
    finally:
        os.chmod(folder / locked, stat.S_IREAD | stat.S_IWRITE)
    assert _list(api) == kept and _files(folder) == files  # no image left behind either


def test_thirty_signatures_at_most(api, folder):
    for n in range(30):
        _add(api, n)
    refused = api("POST", "", {"kind": "draw", "width": 10, "height": 10, "png": _url(_png(99))}, 422)
    assert refused["error"] == "signature_gardee_too_many"
    assert len(_list(api)) == 30
    api("DELETE", "/premiere")
    _add(api, 99)
    assert len(_list(api)) == 30


def test_forgetting_them_all_removes_every_file(api, folder):
    for n in range(3):
        _add(api, n)
    (folder / "signatures_gardees-0a0a0a0a.jpg").write_bytes(b"an image left by a stop")
    (folder / "mentions.json").write_text("{}", encoding="utf-8")
    assert api("DELETE") == {"signature": None}
    assert _files(folder) == ["mentions.json"] and _list(api) == []


def test_no_name_text_nor_image_in_a_log_an_address_or_a_refusal(make_server, folder, caplog, capfd):
    server = make_server()
    caplog.set_level(logging.DEBUG)
    for name in ("uvicorn", "uvicorn.error", "uvicorn.access", "fastapi", "app"):
        caplog.set_level(logging.DEBUG, logger=name)
        logging.getLogger(name).addHandler(caplog.handler)
    refusals = []
    try:
        with httpx.Client(base_url=server.url, headers=server.headers(), timeout=20) as c:
            font = overlay.handwriting_fonts()[0]["id"]
            typed = {"kind": "typed", "width": 90, "height": 30, "png": _url(_png(77)), "text": "Zoroastre Quint",
                     "font": font, "color": "#000000", "name": "Wagonnet secret"}
            assert c.post(ROUTE, json=typed).status_code == 200
            kept = c.post(ROUTE, json=typed).json()["signature"]
            assert c.put(ROUTE + f"/{kept['id']}/nom", json={"name": "Wagonnet discret"}).status_code == 200
            assert c.post(ROUTE + "/taille", json={"id": kept["id"], "width": 80, "height": 25}).status_code == 200
            refusals += [c.post(ROUTE, json={**typed, "name": "Wagonnet" * 9}), c.post(ROUTE, json={**typed, "font": "x"}),
                         c.put(ROUTE + f"/{kept['id']}/nom", json={"name": "Wagonnet​"}),
                         c.put(ROUTE + "/deadbeef/nom", json={"name": "Wagonnet"}),
                         c.post(ROUTE, json={**typed, "png": _url(b"Wagonnet")})]
            os.chmod(folder / "signatures_gardees.json", stat.S_IREAD)
            refusals += [c.post(ROUTE, json=typed), c.put(ROUTE + f"/{kept['id']}/nom", json={"name": "Wagonnet"})]
            os.chmod(folder / "signatures_gardees.json", stat.S_IREAD | stat.S_IWRITE)
            assert c.delete(ROUTE + "/" + kept["id"]).status_code == 200
            logging.getLogger("uvicorn.access").info("canary of the capture")
    finally:
        for name in ("uvicorn", "uvicorn.error", "uvicorn.access", "fastapi", "app"):
            logging.getLogger(name).removeHandler(caplog.handler)
    assert all(r.status_code >= 400 for r in refusals), [r.status_code for r in refusals]
    out, err = capfd.readouterr()
    logged = "\n".join(rec.getMessage() for rec in caplog.records)
    assert "canary of the capture" in logged and kept["id"] in logged  # the capture works: the ids are there
    seen = "\n".join([out, err, logged, *(r.text for r in refusals)])
    image = base64.b64encode(_png(77)).decode("ascii")
    assert [w for w in ("Wagonnet", "Zoroastre", "Quint", image[:60], image[-60:]) if w in seen] == []

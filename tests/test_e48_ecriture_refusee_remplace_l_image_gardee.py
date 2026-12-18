"""Step 48, defect of the security pass (round 2): a refused write of the kept signature still
replaces its image.

``keep`` of app/routes/signature_gardee.py writes the image first (signature_gardee.png), then the
JSON. When the JSON cannot be written (here a read-only signature_gardee.json; a crash between the
two writes ends the same way), the route answers 422 signature_gardee_write_failed and the page
says « La signature n'a pas pu être gardée sur ce PC », yet the image of the old kept signature is
already replaced: the store now pairs the old description (a typed name « Alice Martin ») with the
picture of the new drawing. The window shows the new drawing, « Utiliser cette signature » lays
the old name.

Expected (pass brief, point 3: a write interrupted or refused leaves the old file whole): after the
refusal, the kept signature is the one before, image and description.

Since step 79 a new signature is added beside the kept one: the file it writes, made read-only here, is the
list signatures_gardees.json, and every signature kept before stays as it was.
"""

from __future__ import annotations

import base64
import os
import stat

import httpx
import pymupdf
import pytest


def _png(color) -> bytes:
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 60, 20), True)
    pix.set_rect(pix.irect, (255, 255, 255, 0))
    pix.set_rect(pymupdf.IRect(5, 8, 55, 12), (*color, 255))
    return pix.tobytes("png")


def _url(data: bytes) -> str:
    return "data:image/png;base64," + base64.b64encode(data).decode("ascii")


@pytest.fixture
def folder(tmp_path, monkeypatch):
    target = tmp_path / "prefs" / "preferences.json"
    monkeypatch.setenv("EDITEUR_PDF_PREFERENCES", str(target))
    return target.parent


def test_a_refused_write_leaves_the_kept_signature_whole(make_server, folder):
    server = make_server()
    url = server.url + "/api/signature-gardee"
    old_picture, new_drawing = _png((200, 0, 0)), _png((0, 0, 200))
    r = httpx.post(url, json={"kind": "typed", "width": 100, "height": 30, "png": _url(old_picture),
                              "text": "Alice Martin", "font": "win:segoesc.ttf", "color": "#000000"},
                   headers=server.headers(), timeout=20)
    assert r.status_code == 200, r.text
    before = httpx.get(url, headers=server.headers(), timeout=20).json()["signature"]
    assert before["kind"] == "typed" and before["image"] == _url(old_picture)  # the decor
    r = httpx.post(url, json={"kind": "draw", "width": 80, "height": 25, "png": _url(_png((0, 200, 0)))},
                   headers=server.headers(), timeout=20)
    assert r.status_code == 200, r.text
    before = httpx.get(url + "/liste", headers=server.headers(), timeout=20).json()["signatures"]
    assert len(before) == 2
    js = folder / "signatures_gardees.json"
    os.chmod(js, stat.S_IREAD)
    try:
        r = httpx.post(url, json={"kind": "draw", "width": 50, "height": 15, "png": _url(new_drawing)},
                       headers=server.headers(), timeout=20)
        assert r.status_code == 422 and r.json()["error"] == "signature_gardee_write_failed", r.text  # refused
        after = httpx.get(url + "/liste", headers=server.headers(), timeout=20).json()["signatures"]
    finally:
        os.chmod(js, stat.S_IWRITE | stat.S_IREAD)
    assert after == before, ("the refused write changed the kept signatures",
                             [(s["kind"], s.get("text"), s["image"] == _url(new_drawing)) for s in after])

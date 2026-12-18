"""Step 48, defect of the security pass (round 2): a JSON integer too large for a float makes the new
routes answer 500.

``_side`` of app/routes/signature_gardee.py and ``_style`` of app/routes/mentions.py call
``math.isfinite`` on any int, which raises OverflowError past 1e308 (the trap overlay._number
guards against: « JSON integers have no bound »). So a width, a height or a size written with 400
digits gives « Internal Server Error », in a body sent to POST /api/signature-gardee, POST
/api/signature-gardee/taille or PUT /api/mentions/style, and in a damaged signature_gardee.json or
style_texte.json read by GET.

Expected (pass brief, point 2 and 6; recipe point 9): a coded refusal (422) for a body, « nothing
kept » or « no style » (200) for a damaged file; never a 500.
"""

from __future__ import annotations

import base64
import json

import httpx
import pymupdf
import pytest

BIG = "1" + "0" * 400


def _png() -> bytes:
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 60, 20), True)
    pix.set_rect(pix.irect, (255, 255, 255, 0))
    pix.set_rect(pymupdf.IRect(5, 8, 55, 12), (200, 30, 30, 255))
    return pix.tobytes("png")


URL = "data:image/png;base64," + base64.b64encode(_png()).decode("ascii")


@pytest.fixture
def folder(tmp_path, monkeypatch):
    target = tmp_path / "prefs" / "preferences.json"
    monkeypatch.setenv("EDITEUR_PDF_PREFERENCES", str(target))
    return target.parent


BODIES = [
    pytest.param("POST", "/api/signature-gardee",
                 '{"kind": "draw", "width": %s, "height": 10, "png": "%s"}' % (BIG, URL), id="keep-width"),
    pytest.param("POST", "/api/signature-gardee/taille", '{"width": 10, "height": %s}' % BIG, id="size-height"),
    pytest.param("PUT", "/api/mentions/style", '{"font": "helv", "size": %s, "color": "#000000"}' % BIG,
                 id="style-size"),
]


@pytest.mark.parametrize("method, path, body", BODIES)
def test_a_huge_integer_in_a_body_is_a_coded_refusal(make_server, folder, method, path, body):
    assert isinstance(json.loads(body).get("width", json.loads(body).get("height", json.loads(body).get("size"))),
                      int)  # the decor: well formed JSON, an integer past the floats
    server = make_server()
    r = httpx.request(method, server.url + path, content=body.encode(),
                      headers={**server.headers(), "Content-Type": "application/json"}, timeout=20)
    assert r.status_code < 500, (path, r.status_code, r.text[:200])


FILES = [
    pytest.param("signature_gardee.json", '{"kind": "draw", "format": "png", "width": %s, "height": 10}' % BIG,
                 "/api/signature-gardee", id="kept-signature"),
    pytest.param("style_texte.json", '{"font": "helv", "size": %s, "color": "#000000"}' % BIG,
                 "/api/mentions/style", id="style"),
]


@pytest.mark.parametrize("name, content, path", FILES)
def test_a_huge_integer_in_a_damaged_file_reads_as_nothing(make_server, folder, name, content, path):
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "signature_gardee.png").write_bytes(_png())
    (folder / name).write_text(content, encoding="utf-8")
    assert json.loads((folder / name).read_text(encoding="utf-8"))  # the decor: JSON that Python reads
    server = make_server()
    r = httpx.get(server.url + path, headers=server.headers(), timeout=20)
    assert r.status_code == 200, (path, r.status_code, r.text[:200])

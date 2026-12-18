"""Step 65, B13 (48/B09, point 16 of the recipe): the style of the mentions and the typed signature
refuse a font that is not one of the list.

``PUT /api/mentions/style`` (app/routes/mentions.py) and ``POST /api/signature-gardee`` for a typed
name (app/routes/signature_gardee.py) checked the font with ``one_line`` only: ``{"font": "inconnue
../../x"}`` answered 200 and was kept as it was. Expected: a font that is not a font of the list
(``overlay.list_fonts`` for the style, ``overlay.handwriting_fonts`` for a typed name) is refused
with its true cause, nothing written.
"""

from __future__ import annotations

import base64

import httpx
import pymupdf
import pytest

from app.engine import overlay
from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401 - autouse: never the real folder of the preferences

UNKNOWN = "inconnue ../../x"


@pytest.fixture
def folder(tmp_path, monkeypatch):
    target = tmp_path / "prefs" / "preferences.json"
    monkeypatch.setenv("EDITEUR_PDF_PREFERENCES", str(target))
    return target.parent


def _png() -> bytes:
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 60, 20), True)
    pix.set_rect(pix.irect, (255, 255, 255, 0))
    pix.set_rect(pymupdf.IRect(5, 8, 55, 12), (20, 20, 20, 255))
    return pix.tobytes("png")


def test_the_style_refuses_a_font_that_is_not_of_the_list(make_server, folder):
    server = make_server()
    url = server.url + "/api/mentions/style"
    r = httpx.put(url, json={"font": UNKNOWN, "size": 12, "color": "#000000"}, headers=server.headers(), timeout=20)
    assert r.status_code == 422, r.text
    assert "font" in r.json()["detail"] and "size" not in r.json()["detail"], r.text  # its true cause
    assert not (folder / "style_texte.json").exists()
    # a font of the list is still kept
    r = httpx.put(url, json={"font": "tiro", "size": 12, "color": "#000000"}, headers=server.headers(), timeout=20)
    assert r.status_code == 200 and r.json()["style"]["font"] == "tiro", r.text


def test_the_typed_signature_refuses_a_font_that_is_not_a_handwriting_font(make_server, folder):
    assert overlay.handwriting_fonts(), "precondition: a handwriting font is installed"
    server = make_server()
    url = server.url + "/api/signature-gardee"
    body = {"kind": "typed", "width": 120, "height": 40, "text": "Jeanne Martin", "color": "#000000",
            "png": "data:image/png;base64," + base64.b64encode(_png()).decode("ascii")}
    r = httpx.post(url, json={**body, "font": UNKNOWN}, headers=server.headers(), timeout=20)
    assert r.status_code == 422, r.text
    assert "font" in r.json()["detail"], r.text
    assert not (folder / "signature_gardee.json").exists()
    good = overlay.handwriting_fonts()[0]["id"]
    r = httpx.post(url, json={**body, "font": good}, headers=server.headers(), timeout=20)
    assert r.status_code == 200 and r.json()["signature"]["font"] == good, r.text

"""Step 66, point 3 of the recipe: a style or a typed signature kept before step 66 with a font
that is not (or no more) of the list still opens, its font falling back on the default.

The routes now refuse such a font on writing (66 B13); reading stays tolerant: the style of
« Texte » falls back on ``DEFAULT_STYLE["font"]`` (Helvetica), a typed signature on the first
handwriting font of the list.
"""

from __future__ import annotations

import json

import httpx
import pymupdf
import pytest

from app.engine import overlay
from app.routes import mentions
from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401 - autouse: never the real folder of the preferences

GONE = "Courier"  # a name, not an id of the list ('cour')


@pytest.fixture
def folder(tmp_path, monkeypatch):
    target = tmp_path / "prefs" / "preferences.json"
    target.parent.mkdir(parents=True)
    monkeypatch.setenv("EDITEUR_PDF_PREFERENCES", str(target))
    return target.parent


def _png() -> bytes:
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 60, 20), True)
    pix.set_rect(pix.irect, (255, 255, 255, 0))
    pix.set_rect(pymupdf.IRect(5, 8, 55, 12), (20, 20, 20, 255))
    return pix.tobytes("png")


def test_a_kept_style_with_an_unknown_font_opens_in_the_default_font(make_server, folder):
    assert GONE not in [f["id"] for f in overlay.list_fonts()]
    (folder / "style_texte.json").write_text(
        json.dumps({"font": GONE, "size": 18, "color": "#123456"}), encoding="utf-8")
    server = make_server()
    r = httpx.get(server.url + "/api/mentions/style", headers=server.headers(), timeout=20)
    assert r.status_code == 200, r.text
    assert r.json()["style"] == {"font": mentions.DEFAULT_STYLE["font"], "size": 18.0, "color": "#123456"}, r.text


def test_a_kept_typed_signature_with_an_unknown_font_opens_in_the_first_handwriting_font(make_server, folder):
    offered = overlay.handwriting_fonts()
    assert offered, "precondition: a handwriting font is installed"
    (folder / "signature_gardee.png").write_bytes(_png())
    (folder / "signature_gardee.json").write_text(json.dumps(
        {"kind": "typed", "format": "png", "width": 120, "height": 40, "text": "Jeanne Martin",
         "font": "segoesc", "color": "#000000"}), encoding="utf-8")
    server = make_server()
    r = httpx.get(server.url + "/api/signature-gardee", headers=server.headers(), timeout=20)
    assert r.status_code == 200, r.text
    signature = r.json()["signature"]
    assert signature is not None and signature["font"] == offered[0]["id"], r.text
    assert signature["text"] == "Jeanne Martin" and signature["image"].startswith("data:image/png;base64,"), r.text

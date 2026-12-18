"""Step 48, defect of the closing security pass (round 3): a typed name that holds a lone surrogate
makes /api/signature-gardee answer 500.

The text of a typed signature is the one value of app/routes/signature_gardee.py that does not
pass a strict check: ``_signature`` only asks for a str, not blank, 120 characters at most, without
``\\n``. JSON admits the escape ``\\ud800`` (half of a UTF-16 pair), which Python reads as a lone
surrogate that UTF-8 cannot write. So:

* POST /api/signature-gardee ``{"kind": "typed", "text": "Jean \\ud800", ...}`` reaches
  ``json.dumps(entry).encode("utf-8")`` in ``keep`` and raises UnicodeEncodeError: « Internal
  Server Error » (the same category as B07, a body that makes a new route answer 500);
* a signature_gardee.json damaged with that escape in ``text`` is accepted by ``_signature`` and
  GET /api/signature-gardee fails to serialize its answer: 500 instead of « nothing kept ».

The mentions refuse the same character (``_text`` drops the category Cs), the style font too
(``isprintable``): only the typed name lacks the check.

Expected (brief of the pass, points 2 and 6; recipe point 9): a coded refusal (422) for the body,
nothing written; « nothing kept » (200, ``signature`` null) for the damaged file. Never a 500.
"""

from __future__ import annotations

import base64
import json

import httpx
import pymupdf
import pytest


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


def _body(text_json: str) -> str:
    return ('{"kind": "typed", "width": 100, "height": 30, "text": %s, "font": "win:segoesc.ttf", '
            '"color": "#000000", "png": "%s"}' % (text_json, URL))


def test_a_lone_surrogate_in_the_typed_name_is_a_coded_refusal(make_server, folder):
    server = make_server()
    headers = {**server.headers(), "Content-Type": "application/json"}
    # the decor: the same body with an ordinary name is kept (the rest of the body is right)
    ok = httpx.post(server.url + "/api/signature-gardee", content=_body('"Jean Dupont"').encode(),
                    headers=headers, timeout=20)
    assert ok.status_code == 200 and ok.json()["signature"]["text"] == "Jean Dupont", ok.text
    body = _body('"Jean \\ud800 Dupont"')
    assert json.loads(body)["text"] == "Jean \ud800 Dupont"  # well formed JSON, a lone surrogate
    r = httpx.post(server.url + "/api/signature-gardee", content=body.encode(), headers=headers, timeout=20)
    assert r.status_code < 500, (r.status_code, r.text[:200])
    assert r.status_code == 422, (r.status_code, r.text[:200])
    # the signature kept before stays whole
    kept = httpx.get(server.url + "/api/signature-gardee", headers=server.headers(), timeout=20)
    assert kept.status_code == 200 and kept.json()["signature"]["text"] == "Jean Dupont", kept.text[:200]


def test_a_lone_surrogate_in_a_damaged_store_reads_as_nothing_kept(make_server, folder):
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "signature_gardee.png").write_bytes(_png())
    (folder / "signature_gardee.json").write_text(
        '{"kind": "typed", "format": "png", "width": 100, "height": 30, "text": "Jean \\ud800", '
        '"font": "win:segoesc.ttf", "color": "#000000"}', encoding="utf-8")
    assert json.loads((folder / "signature_gardee.json").read_text(encoding="utf-8"))  # JSON Python reads
    server = make_server()
    r = httpx.get(server.url + "/api/signature-gardee", headers=server.headers(), timeout=20)
    assert r.status_code == 200, (r.status_code, r.text[:200])
    assert r.json() == {"signature": None}

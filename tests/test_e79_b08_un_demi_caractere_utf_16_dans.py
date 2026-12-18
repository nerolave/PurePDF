"""Step 79, security pass: one entry of the list of the kept signatures whose name holds a lone surrogate
(``"\\ud800"``, valid JSON, which json.loads gives back as it is) made every change of the OTHER signatures answer
500: the description is written back as read, and it cannot be encoded. « Oublier » removed the image of the
signature first, so a refused forgetting left its name on the PC, out of reach of the list.

Expected: no malformed file makes a route answer 500; a wrong value of one signature never keeps another one from
being kept, renamed, used or forgotten.
"""

from __future__ import annotations

import base64
import json

import httpx
import pymupdf
import pytest

ROUTE = "/api/signature-gardee"


def _url(shade: int) -> str:
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 60, 20), True)
    pix.set_rect(pix.irect, (255, 255, 255, 0))  # a transparent background, as a drawn signature has
    pix.set_rect(pymupdf.IRect(10, 5, 40, 15), (shade, 30, 30, 255))
    return "data:image/png;base64," + base64.b64encode(pix.tobytes("png")).decode("ascii")


@pytest.mark.xfail(strict=True, raises=AssertionError, reason="B08 carried over to the hardening step")
@pytest.mark.parametrize("change", ["keep", "rename", "use", "forget", "forget the first"])
def test_a_wrong_name_of_one_signature_blocks_no_other(make_server, tmp_path, monkeypatch, change):
    folder = tmp_path / "prefs"
    monkeypatch.setenv("EDITEUR_PDF_PREFERENCES", str(folder / "preferences.json"))
    server = make_server()
    with httpx.Client(base_url=server.url, headers=server.headers(), timeout=20) as c:
        ids = {}
        for shade, name in ((10, "Alice"), (100, "Bob"), (200, "Chloe")):
            kept = c.post(ROUTE, json={"kind": "draw", "width": 100, "height": 30, "png": _url(shade), "name": name})
            assert kept.status_code == 200
            ids[name] = kept.json()["signature"].get("id", "premiere")
        path = folder / "signatures_gardees.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        assert [s["name"] for s in data["signatures"]] == ["Bob", "Chloe"]  # the decor
        data["signatures"][0]["name"] = "\ud800"
        path.write_text(json.dumps(data), encoding="utf-8")  # written "\ud800", in ASCII
        assert {ids["Alice"], ids["Chloe"]} <= {s["id"] for s in c.get(ROUTE + "/liste").json()["signatures"]}

        chloe = ROUTE + "/" + ids["Chloe"]
        answer = {
            "keep": lambda: c.post(ROUTE, json={"kind": "draw", "width": 50, "height": 20, "png": _url(50), "name": "Dan"}),
            "rename": lambda: c.put(chloe + "/nom", json={"name": "Chloe B"}),
            "use": lambda: c.post(ROUTE + "/taille", json={"id": ids["Chloe"], "width": 60, "height": 20}),
            "forget": lambda: c.delete(chloe),
            "forget the first": lambda: c.delete(ROUTE + "/" + ids["Alice"]),
        }[change]()
        assert answer.status_code == 200, (change, answer.status_code, sorted(p.name for p in folder.iterdir()))

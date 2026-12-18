"""Step 23, B35 (B39 of step 20): a lone surrogate (``\\ud800``) in a path sent to the server.

Defect: ``{"path": "<existing folder>/x\\ud800.pdf"}`` sent to ``/api/document/save`` (with the
token) answered 500 Internal Server Error in plain text, after the file had been written; the
same 500 on ``/api/document/open-path`` and ``/api/convert/pdf-to-images``.

Expected (recipe 23, point 9, rule B12 of step 03): a string holding a lone surrogate gets a
coded refusal, whose detail the page shows in French, never a 500; and nothing is written
before that refusal. Every route that takes a path from the page is tried, whatever way it
reads its body (pydantic model, JSON read by hand, multipart options aside).
"""

from __future__ import annotations

import json

import httpx
import pytest

from app.engine import document
from fixtures import e06_pdfs

LONE = "\ud800"


@pytest.fixture
def api(make_server):
    server = make_server()

    def post(path, body):
        # json.dumps writes ASCII: the lone surrogate travels as the escape \\ud800
        return httpx.post(f"{server.url}{path}", content=json.dumps(body),
                          headers={**server.headers(), "Content-Type": "application/json"},
                          timeout=60)

    return post


def _routes(folder: str, rev: int) -> dict[str, dict]:
    target = f"{folder}\\x{LONE}.pdf"
    return {
        "/api/document/open-path": {"path": target},
        "/api/document/save": {"path": target},
        "/api/convert/pdf-to-images": {"all": True, "path": f"{folder}\\x{LONE}.png"},
        "/api/convert/pdf-to-word": {"path": f"{folder}\\x{LONE}.docx"},
        "/api/pages/extract": {"pages": [0], "path": target},
        "/api/pages/insert": {"paths": [target]},
        "/api/pages/merge": {"paths": [target]},
        "/api/convert/images-to-pdf": {"paths": [f"{folder}\\x{LONE}.png"]},
        "/api/overlay/image-path": {"path": f"{folder}\\x{LONE}.png"},
        "/api/structure/protect": {"password": "Mot-de-passe-1", "confirmation": "Mot-de-passe-1",
                                   "path": target, "revision": rev},
        "/api/structure/unprotect": {"path": target, "revision": rev},
        "/api/structure/write": {"opening": {"mode": "none"}, "path": target, "revision": rev},
    }


@pytest.mark.parametrize("route", list(_routes("C:\\x", 0)))
def test_lone_surrogate_in_a_path_is_refused_before_any_write(api, tmp_path, route):
    source = tmp_path / "source.pdf"
    source.write_bytes(e06_pdfs.CASES["plain"]())
    document.open_path(str(source), discard=True)
    out = tmp_path / "sortie"
    out.mkdir()
    before = document.info()
    body = _routes(str(out), before["revision"])[route]

    r = api(route, body)

    written = sorted(p.name for p in out.iterdir())
    assert written == [], f"{route} wrote {written!r} (status {r.status_code})"
    assert 400 <= r.status_code < 500, f"{route}: {r.status_code} {r.text[:200]}"
    reply = r.json()
    assert reply.get("error"), reply
    assert document.info()["revision"] == before["revision"]

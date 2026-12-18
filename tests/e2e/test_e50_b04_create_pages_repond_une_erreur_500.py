"""Step 50, validator t2 (security): ``POST /api/formprep/create-pages`` answers an error 500
(« Internal Server Error », no code, no French detail) to an entry of a wrong type.

``check_create_pages`` (app/engine/formprep.py) reads the entries before checking their type:
``len(p.get("items") or [])`` raises TypeError when ``items`` is a number or a boolean, and
``page in seen`` raises TypeError when ``page`` is a list or an object (unhashable). Neither is a
DocumentError, so no handler of app/server.py turns it into a coded refusal.

Expected (property 2 of the security pass, as create-many and every other route of the project
do): a refusal in 4xx with a code (``invalid_input``), never a 500, and nothing written (fields,
revision and history unchanged).
"""
from __future__ import annotations

import http.client
import json

import pytest

from app.engine import document
from fixtures import e50_pdfs

GOOD = {"kind": "checkbox", "rect": [500, 700, 515, 715]}

BAD = [
    pytest.param({"page": [0], "items": [GOOD]}, id="page-is-a-list"),
    pytest.param({"page": {"n": 0}, "items": [GOOD]}, id="page-is-an-object"),
    pytest.param({"page": 0, "items": 5}, id="items-is-a-number"),
    pytest.param({"page": 0, "items": True}, id="items-is-a-boolean"),
]


def _call(server, path, body=None):
    conn = http.client.HTTPConnection("127.0.0.1", server.port, timeout=30)
    try:
        conn.request("GET" if body is None else "POST", path,
                     body=None if body is None else json.dumps(body).encode(),
                     headers={**server.headers(), "Content-Type": "application/json"})
        reply = conn.getresponse()
        text = reply.read().decode("utf-8", "replace")
        try:
            return reply.status, json.loads(text)
        except ValueError:
            return reply.status, text
    finally:
        conn.close()


def _state(server):
    status, fields = _call(server, "/api/formprep/fields")
    if status != 200:
        raise RuntimeError(f"GET /api/formprep/fields: {status} {fields}")
    info = document.info()
    return fields, (len(fields["fields"]), info["revision"], info["can_undo"], info["undo_label"], info["modified"])


@pytest.mark.parametrize("bad", BAD)
def test_a_wrongly_typed_entry_is_refused_in_4xx_and_writes_nothing(server, bad):
    document.open_bytes(e50_pdfs.flat_pages(2, blank=()), name="fiches.pdf")
    fields, before = _state(server)
    # precondition, read apart: the same request with a well typed entry reaches the route and writes
    # (then undone), so the token, the revision and the body are those the route accepts
    good = _call(server, "/api/formprep/create-pages", {
        "doc_token": fields["doc_token"], "revision": before[1], "pages": [{"page": 0, "items": [GOOD]}]})
    if good[0] != 200:
        raise RuntimeError(f"a well typed create-pages is refused: {good}")
    if _call(server, "/api/document/undo", {})[0] != 200:
        raise RuntimeError("undo refused")
    fields, before = _state(server)

    status, reply = _call(server, "/api/formprep/create-pages", {
        "doc_token": fields["doc_token"], "revision": before[1], "pages": [bad]})
    _, after = _state(server)
    assert after == before, (before, after)
    assert 400 <= status < 500 and isinstance(reply, dict) and reply.get("error"), (status, reply)

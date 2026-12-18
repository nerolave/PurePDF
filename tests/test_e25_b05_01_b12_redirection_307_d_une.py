"""Step 25, B05 (01/B12): a 307 redirection of a page image sends the token back in Location.

Defect: ``GET /api/document/page/0.png/?token=...`` (a final slash) was answered by the
slash redirection of FastAPI: 307 with ``Location`` repeating the address, token included.

Expected: no reply carries the token, in a header or in its body.
"""

from __future__ import annotations

import httpx
import pytest

from app.engine import document
from fixtures import e25_m3_pdfs as f


@pytest.mark.parametrize("address", [
    "/api/document/page/0.png/?token={t}",
    "/api/document/page/0.png/?zoom=1&rev={r}&token={t}",
    "/api/document/?token={t}",
    "/api/document/page/0.png?token={t}&x=/",
])
def test_no_reply_carries_the_token(make_server, address):
    server = make_server()
    revision = document.open_bytes(f.words_pdf(), name="a.pdf")["revision"]
    url = server.url + address.format(t=server.token, r=revision)
    reply = httpx.get(url, timeout=30, follow_redirects=False)
    said = "\n".join(f"{k}: {v}" for k, v in reply.headers.items()) + "\n" + reply.text
    assert server.token not in said, (reply.status_code, dict(reply.headers))
    assert not 300 <= reply.status_code < 400, (reply.status_code, dict(reply.headers))


def test_the_page_image_is_still_served(make_server):
    server = make_server()
    document.open_bytes(f.words_pdf(), name="a.pdf")
    reply = httpx.get(f"{server.url}/api/document/page/0.png?token={server.token}", timeout=30)
    assert reply.status_code == 200 and reply.content.startswith(b"\x89PNG")

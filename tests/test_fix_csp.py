"""Fix of 2026-12-27: the page of the editor carries a Content-Security-Policy.

Nothing of a PDF should ever reach the page as code; if something did, the policy keeps it from
running (no inline script, no script of another origin) and from sending anything out by a
request (connections, images, fonts, forms). ``tests/e2e/test_fix_csp_page.py`` proves the effect in a browser.
"""

from __future__ import annotations

from starlette.testclient import TestClient

from app.server import create_app

PORT = 8765


def _policy() -> dict[str, list[str]]:
    client = TestClient(create_app(token="t" * 32, port=PORT), base_url=f"http://127.0.0.1:{PORT}")
    reply = client.get("/")
    assert reply.status_code == 200
    parts = [d.split() for d in reply.headers["content-security-policy"].split(";") if d.strip()]
    return {p[0]: p[1:] for p in parts}


def test_all_that_is_not_named_is_refused():
    policy = _policy()
    assert policy["default-src"] == ["'none'"]
    assert policy["form-action"] == ["'none'"] and policy["base-uri"] == ["'none'"]


def test_scripts_come_from_the_server_only_and_never_inline():
    # 'unsafe-eval' stays: pywebview builds window.pywebview.api by « new Function » and reads
    # the page by « eval »; without it the real window loses its native functions.
    assert sorted(_policy()["script-src"]) == ["'self'", "'unsafe-eval'"]


def test_no_directive_opens_the_page_to_another_machine():
    local = {"'self'", "'none'", "'unsafe-inline'", "'unsafe-eval'", "data:", "blob:", "http://127.0.0.1:*"}
    for name, sources in _policy().items():
        assert set(sources) <= local, name
    assert _policy()["connect-src"] == ["'self'"]


def test_the_tabs_may_frame_and_be_framed_on_this_pc():
    # each tab is an iframe served by a child of its own, on another port of 127.0.0.1
    policy = _policy()
    assert policy["frame-src"] == ["http://127.0.0.1:*"]
    assert policy["frame-ancestors"] == ["http://127.0.0.1:*"]

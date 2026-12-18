"""Fix of 2026-11-29 (review of the engine, finding 15): the guard of the server checked the
``http`` scopes only.

``_Guard`` let any ``websocket`` scope through, without the Host check and without the token. No
route of the application is a websocket today; the first one added would have been open to any
web page of the PC (a browser does not apply the same origin policy to a websocket).

Expected: a websocket connection is held to the same rule as a request: refused before the route
runs without the right Host or, under ``/api/``, without the token.

The websocket route is added to the application built by ``create_app``, in the test only. The
test client of Starlette names its own host (``testserver``) on a websocket: each connection
gives its Host header itself.
"""

from __future__ import annotations

import pytest
from starlette.testclient import TestClient
from starlette.websockets import WebSocket, WebSocketDisconnect

from app.server import create_app

TOKEN = "t" * 32
PORT = 8765
HOST = f"127.0.0.1:{PORT}"


@pytest.fixture
def served():
    """(connect(path, host, token), list of the paths whose route ran)."""
    app = create_app(token=TOKEN, port=PORT)
    reached = []

    async def echo(websocket: WebSocket):
        reached.append(websocket.url.path)
        await websocket.accept()
        await websocket.send_text("open")
        await websocket.close()

    app.add_api_websocket_route("/api/progress", echo)
    app.add_api_websocket_route("/progress", echo)
    client = TestClient(app, base_url=f"http://{HOST}")

    def connect(path: str, host: str = HOST, token: str | None = None):
        headers = {"Host": host}
        if token is not None:
            headers["X-Editor-Token"] = token
        return client.websocket_connect(path, headers=headers)

    connect.client = client
    return connect, reached


def test_a_websocket_under_api_without_the_token_is_refused(served):
    connect, reached = served
    with pytest.raises(WebSocketDisconnect):
        with connect("/api/progress"):
            pass
    assert reached == []  # refused before the route ran


def test_a_websocket_with_a_wrong_token_is_refused(served):
    connect, reached = served
    with pytest.raises(WebSocketDisconnect):
        with connect("/api/progress", token="x" * 32):
            pass
    assert reached == []


@pytest.mark.parametrize("path", ["/api/progress", "/progress"])
def test_a_websocket_from_another_host_is_refused(served, path):
    connect, reached = served
    with pytest.raises(WebSocketDisconnect):
        with connect(path, host=f"attacker.example:{PORT}", token=TOKEN):
            pass
    assert reached == []


@pytest.mark.parametrize("path, token", [("/api/progress", TOKEN), ("/progress", None)])
def test_a_websocket_with_the_host_and_the_token_its_path_asks_is_served(served, path, token):
    connect, reached = served
    with connect(path, token=token) as ws:
        assert ws.receive_text() == "open"
    assert reached == [path]


def test_http_requests_are_guarded_as_before(served):
    client = served[0].client
    assert client.get("/api/modules").status_code == 403
    assert client.get("/api/modules", headers={"X-Editor-Token": TOKEN}).status_code == 200
    assert client.get("/", headers={"Host": f"attacker.example:{PORT}"}).status_code == 403

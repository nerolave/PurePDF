"""Step 47, B08: when the engine of the page is stopped, the home screen says so the way the rest
of the page does (the banner « arrêté » of step 31, the message of a network refusal), and never
speaks of a network share or a disk for a file that is on the local disk.

The engine is really stopped: the test starts its own uvicorn server, then asks it to exit and
checks that its port refuses a connection before the gesture. Nothing is simulated in the page.
"""

from __future__ import annotations

import socket
import uuid

import httpx
import pytest
from playwright.sync_api import expect

from app.server import create_app
from app.window import bind_local_socket, start_server
from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401 - autouse: never the real folder of the preferences

ROWS = "#rc-home .rc-row"
BANNER = "#stuck-banner"
STOPPED = "Le document ne répond plus\u00a0: son traitement s'est arrêté."
SHARE_WORDS = ("injoignable", "partage réseau", "disque")


class _Live:
    """What make_page reads of a server (the LiveServer of tests/conftest.py), plus stop()."""

    def __init__(self, url: str, token: str, port: int):
        self.url, self.token, self.port = url, token, port

    @property
    def page_url(self) -> str:
        return f"{self.url}/#token={self.token}"

    def headers(self) -> dict:
        return {"X-Editor-Token": self.token}


@pytest.fixture
def stoppable(tmp_path):
    """A server of the application with its handle, so the test can stop its engine."""
    sock = bind_local_socket()
    port = sock.getsockname()[1]
    token = uuid.uuid4().hex
    server, thread = start_server(create_app(token=token, port=port), sock)
    live = _Live(f"http://127.0.0.1:{port}", token, port)

    def stop():
        server.should_exit = True
        thread.join(timeout=10)
        assert not thread.is_alive(), "the engine did not stop"
        with pytest.raises(OSError):   # precondition: the port refuses, the engine is gone
            socket.create_connection(("127.0.0.1", port), timeout=1).close()

    live.stop = stop
    yield live
    server.should_exit = True
    thread.join(timeout=10)


def _home_with_one_local_file(make_page, live, tmp_path):
    folder = tmp_path / "dossier local"
    folder.mkdir()
    path = folder / "alpha.pdf"
    path.write_bytes(b"%PDF-1.4\n")   # only its presence is asked
    got = httpx.post(live.url + "/api/recents/open", json={"path": str(path)},
                     headers=live.headers(), timeout=20)
    assert got.status_code == 200
    page = make_page(live)
    expect(page.locator(ROWS)).to_have_count(1)
    expect(page.locator(ROWS).first).to_have_attribute("data-state", "ok")  # the file is there
    return page


def _said(page) -> str:
    return " | ".join(page.locator(".message").all_inner_texts())


def test_a_click_on_a_recent_file_with_the_engine_stopped_says_the_engine_stopped(make_page, stoppable, tmp_path):
    page = _home_with_one_local_file(make_page, stoppable, tmp_path)
    expect(page.locator(BANNER)).to_be_hidden()
    stoppable.stop()
    page.locator(ROWS).first.locator(".rc-open").click()
    banner = page.locator(BANNER)
    expect(banner).to_be_visible(timeout=5000)
    expect(banner.locator("#stuck-stopped")).to_have_text(STOPPED)
    expect(page.locator(".message.error").filter(has_text="PurePDF ne répond plus")).to_have_count(1)
    page.wait_for_timeout(2500)   # past the longest wait of the check of a file (CHECK_MS)
    said = _said(page)
    assert not any(word in said for word in SHARE_WORDS), said


@pytest.mark.parametrize("gesture", ["remove", "pin"])
def test_a_gesture_of_the_list_with_the_engine_stopped_says_the_engine_stopped(make_page, stoppable, tmp_path, gesture):
    page = _home_with_one_local_file(make_page, stoppable, tmp_path)
    stoppable.stop()
    page.locator(ROWS).first.locator(".rc-" + gesture).click()
    banner = page.locator(BANNER)
    expect(banner).to_be_visible(timeout=5000)   # never a gesture lost without a word
    expect(banner.locator("#stuck-stopped")).to_have_text(STOPPED)
    expect(page.locator(".message.error").filter(has_text="PurePDF ne répond plus")).to_have_count(1)
    expect(page.locator(ROWS)).to_have_count(1)   # the list stays as it was

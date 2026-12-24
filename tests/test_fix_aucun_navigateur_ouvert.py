"""No test opens the browser of the user (2026-12-24): PayPal opened five times at each run of
test_e20_b20, which sends bodies to every route, the one of « Donner par PayPal » included."""

from __future__ import annotations

import os
import webbrowser

from fastapi.testclient import TestClient

from app.routes import soutenir
from app.server import create_app


def test_an_address_opened_by_a_route_stays_in_the_test(opened_outside):
    client = TestClient(create_app(token="t", port=8020), base_url="http://127.0.0.1:8020")
    r = client.post("/api/soutenir/ouvrir", headers={"X-Editor-Token": "t"})
    assert r.status_code == 200, r.text
    assert opened_outside == [soutenir.PAYPAL]


def test_the_guard_covers_the_three_ways_out(opened_outside):
    os.startfile("a.txt")
    webbrowser.open("https://example.org/1")
    webbrowser.open_new_tab("https://example.org/2")
    assert opened_outside == ["a.txt", "https://example.org/1", "https://example.org/2"]

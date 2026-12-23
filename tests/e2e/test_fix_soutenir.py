"""« Soutenir PurePDF » (2026-12-23): the button of « À propos », PayPal, Bitcoin, and Ethereum with USDT and USDC.

The addresses are pinned here, and each QR code shown is read as a phone would: a gift must
never go elsewhere.
"""

from __future__ import annotations

import os

import cv2
import numpy as np
import pytest
from playwright.sync_api import expect

from app.engine import liens
from app.routes import soutenir

PAYPAL = "https://paypal.me/nerolave"
BTC = "bc1qrztdgde6ag4ayffkqzca4m9jqwanlqqlk52vhe"
ETH = "0xf9ed4C8cCEc9eE3185cb60A2c88e0Fc6d3d6c319"   # USDT and USDC too, as ERC-20
COINS = [("btc", BTC, "bitcoin:" + BTC, "Bitcoin"), ("eth", ETH, ETH, "Ethereum")]
SHOTS = os.environ.get("EDITOR_SHOTS")


def _open(page):
    page.locator("#btn-about").click()
    page.get_by_role("button", name="Soutenir PurePDF", exact=True).click()
    box = page.get_by_role("dialog", name="Soutenir PurePDF")
    expect(box).to_be_visible()
    return box


def test_nothing_is_asked_before_the_click_and_the_button_comes_after_the_suggestion(page):
    expect(page.locator("#don-dialog")).to_have_count(0)
    page.locator("#btn-about").click()
    expect(page.locator("#don-open")).to_be_visible()
    expect(page.locator("#e80-open")).to_be_visible()
    order = page.locator("#e80-open, #don-open").evaluate_all("(a) => a.map((b) => b.id)")
    assert order == ["e80-open", "don-open"]
    expect(page.locator("#don-dialog")).to_have_count(0)


@pytest.mark.parametrize("theme", ["clair", "sombre"])
def test_the_code_shown_is_the_address_shown(page, theme):
    if page.evaluate("document.documentElement.dataset.theme") != theme:
        page.locator("#btn-theme").click()
    box = _open(page)
    for key, address, held, _ in COINS:
        expect(box.locator(f"#don-{key} .don-address")).to_have_text(address)
        seen = cv2.imdecode(np.frombuffer(box.locator(f"#don-{key} .don-code").screenshot(scale="css"), np.uint8), cv2.IMREAD_COLOR)
        seen = cv2.resize(seen, None, fx=4, fy=4, interpolation=cv2.INTER_NEAREST)
        assert cv2.QRCodeDetectorAruco().detectAndDecode(seen)[0] == held
    expect(box.locator("#don-eth")).to_contain_text("Sur le réseau Ethereum seulement")
    if SHOTS:
        page.screenshot(path=os.path.join(SHOTS, f"soutenir-{theme}.png"))


def test_paypal_opens_in_the_browser_once_and_says_when_it_cannot(page, monkeypatch):
    opened = []
    monkeypatch.setattr(liens, "_open_external", opened.append)
    box = _open(page)
    box.get_by_role("button", name="Donner par PayPal").dblclick()
    expect(box.get_by_role("status")).to_have_text("PayPal s'ouvre dans votre navigateur. Merci\u00a0!")
    assert opened == [PAYPAL] == [soutenir.PAYPAL]

    def refused(uri):
        raise OSError("no program")

    monkeypatch.setattr(liens, "_open_external", refused)
    box.get_by_role("button", name="Donner par PayPal").click()
    expect(box.get_by_role("status")).to_have_text("Votre navigateur ne s'est pas ouvert. L'adresse est paypal.me/nerolave.")


def test_the_address_is_copied_and_escape_gives_the_focus_back(page):
    box = _open(page)
    page.evaluate("navigator.clipboard.writeText = async (t) => { window.copied = t; }")
    for key, address, _, name in COINS:
        box.locator(f"#don-copy-{key}").click()
        expect(box.get_by_role("status")).to_have_text(f"Adresse {name} copiée. Merci\u00a0!")
        assert page.evaluate("window.copied") == address
    page.keyboard.press("Escape")
    expect(box).to_be_hidden()
    expect(page.locator("#don-open")).to_be_focused()


def test_the_window_fits_a_small_screen(page):
    page.set_viewport_size({"width": 640, "height": 480})
    box = _open(page)
    frame = box.bounding_box()
    assert frame["x"] >= 0 and frame["x"] + frame["width"] <= 640 and frame["y"] >= 0 and frame["y"] + frame["height"] <= 480
    assert box.evaluate("(d) => d.scrollWidth <= d.clientWidth")
    box.locator("#don-copy-eth").scroll_into_view_if_needed()
    expect(box.locator("#don-copy-eth")).to_be_in_viewport()

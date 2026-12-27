"""« Soutenir PurePDF » (2026-12-23): the button of « À propos », Ko-fi, PayPal, Buy Me a Coffee,
Bitcoin, and Ethereum with USDT and USDC.

The addresses are pinned here, and each QR code shown is read as a phone would: a gift must
never go elsewhere.
"""

from __future__ import annotations

import os
from pathlib import Path

import cv2
import numpy as np
import pytest
from playwright.sync_api import expect

from app.engine import liens
from app.engine.document import DocumentError
from app.routes import soutenir

PAGES = [("paypal", "PayPal", "https://paypal.me/nerolave"),
         ("kofi", "Ko-fi", "https://ko-fi.com/nerolave"),
         ("coffee", "Buy Me a Coffee", "https://buymeacoffee.com/nerolave")]
BTC = "bc1qrztdgde6ag4ayffkqzca4m9jqwanlqqlk52vhe"
ETH = "0xf9ed4C8cCEc9eE3185cb60A2c88e0Fc6d3d6c319"   # USDT and USDC too, as ERC-20
COINS = [("btc", BTC, "bitcoin:" + BTC, "Bitcoin"), ("eth", ETH, ETH, "Ethereum")]
SHOTS = os.environ.get("EDITOR_SHOTS")


def _open(page):
    page.locator("#btn-about").click()
    page.get_by_role("button", name="Soutenir PurePDF", exact=True).click()
    box = page.get_by_role("dialog", name="Offrez un café à PurePDF")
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
    if SHOTS:
        page.wait_for_timeout(300)
        page.screenshot(path=os.path.join(SHOTS, f"soutenir-{theme}.png"))
    for key, address, held, name in COINS:
        box.get_by_role("button", name=f"Donner en {name}", exact=True).click()
        expect(box.locator(f"#don-{key} .don-address")).to_have_text(address)
        seen = cv2.imdecode(np.frombuffer(box.locator(f"#don-{key} .don-code").screenshot(scale="css"), np.uint8), cv2.IMREAD_COLOR)
        seen = cv2.resize(seen, None, fx=4, fy=4, interpolation=cv2.INTER_NEAREST)
        assert cv2.QRCodeDetectorAruco().detectAndDecode(seen)[0] == held
    expect(box.locator("#don-eth")).to_contain_text("Sur le réseau Ethereum seulement")
    if SHOTS:
        page.screenshot(path=os.path.join(SHOTS, f"soutenir-{theme}-eth.png"))


def test_the_button_of_github_offers_the_same_pages():
    text = (Path(__file__).resolve().parents[2] / ".github" / "FUNDING.yml").read_text(encoding="utf-8")
    lines = [line for line in text.splitlines() if line and not line.startswith("#")]
    assert lines == ["ko_fi: nerolave", "buy_me_a_coffee: nerolave",
                     'custom: ["https://paypal.me/nerolave"]']


@pytest.mark.parametrize("body", [{"way": "https://example.com"}, {"way": ["kofi"]}, {"way": None}, ["kofi"], "kofi"])
def test_an_unknown_way_opens_nothing(monkeypatch, body):
    opened = []
    monkeypatch.setattr(liens, "_open_external", opened.append)
    with pytest.raises(DocumentError) as refused:
        soutenir.post_open(body)
    assert refused.value.code == "soutenir_unknown_way" and opened == []


@pytest.mark.parametrize("way, name, address", PAGES)
def test_a_page_opens_in_the_browser_once_and_says_when_it_cannot(page, monkeypatch, way, name, address):
    opened = []
    monkeypatch.setattr(liens, "_open_external", opened.append)
    box = _open(page)
    label = f"Offrir un café avec {name}" if way == "kofi" else f"Donner par {name}"
    give = box.get_by_role("button", name=label, exact=True)
    give.dblclick()
    expect(box.get_by_role("status")).to_have_text(f"{name} s'ouvre dans votre navigateur. Merci\u00a0!")
    assert opened == [address] == [soutenir.WAYS[way]]

    def refused(uri):
        raise OSError("no program")

    monkeypatch.setattr(liens, "_open_external", refused)
    give.click()
    expect(box.get_by_role("status")).to_have_text(
        f"Votre navigateur ne s'est pas ouvert. L'adresse est {address.removeprefix('https://')}.")


def test_the_address_is_copied_and_escape_gives_the_focus_back(page):
    box = _open(page)
    page.evaluate("navigator.clipboard.writeText = async (t) => { window.copied = t; }")
    for key, address, _, name in COINS:
        box.get_by_role("button", name=f"Donner en {name}", exact=True).click()
        box.locator(f"#don-copy-{key}").click()
        expect(box.get_by_role("status")).to_have_text(f"Adresse {name} copiée. Merci\u00a0!")
        assert page.evaluate("window.copied") == address
    page.keyboard.press("Escape")
    expect(box).to_be_hidden()
    expect(page.locator("#don-open")).to_be_focused()


def test_one_coin_is_unfolded_at_a_time_and_none_at_the_next_opening(page):
    box = _open(page)
    btc, eth = (box.get_by_role("button", name=f"Donner en {n}", exact=True) for n in ("Bitcoin", "Ethereum"))
    expect(box.locator(".don-way:visible")).to_have_count(0)
    btc.click()
    expect(box.locator("#don-btc")).to_be_visible()
    expect(btc).to_have_attribute("aria-expanded", "true")
    eth.click()
    expect(box.locator("#don-btc")).to_be_hidden()
    expect(box.locator("#don-eth")).to_be_visible()
    eth.click()
    expect(box.locator(".don-way:visible")).to_have_count(0)
    btc.click()
    page.keyboard.press("Escape")
    page.locator("#don-open").click()
    expect(box).to_be_visible()
    expect(box.locator(".don-way:visible")).to_have_count(0)


def test_the_icons_stand_on_one_line_and_nothing_scrolls(page):
    box = _open(page)
    tops = box.locator(".don-dock .don-round").evaluate_all("(a) => a.map((r) => Math.round(r.getBoundingClientRect().top))")
    assert len(tops) == 4 and len(set(tops)) == 1, tops
    assert box.evaluate("(d) => d.scrollHeight <= d.clientHeight")


def test_the_window_fits_a_small_screen(page):
    page.set_viewport_size({"width": 640, "height": 480})
    box = _open(page)
    frame = box.bounding_box()
    assert frame["x"] >= 0 and frame["x"] + frame["width"] <= 640 and frame["y"] >= 0 and frame["y"] + frame["height"] <= 480
    assert box.evaluate("(d) => d.scrollWidth <= d.clientWidth")
    box.get_by_role("button", name="Donner en Ethereum", exact=True).click()
    assert box.evaluate("(d) => d.scrollWidth <= d.clientWidth")
    box.locator("#don-copy-eth").scroll_into_view_if_needed()
    expect(box.locator("#don-copy-eth")).to_be_in_viewport()

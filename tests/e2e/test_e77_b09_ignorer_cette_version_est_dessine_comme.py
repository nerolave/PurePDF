"""Step 77, ergonomics: « Ignorer cette version » is drawn as a third framed button, not as the link of the mockup.

The mockup chosen by the human (dossiers/77/ensemble.png, state « disponible ») shows « Ignorer
cette version » as an underlined text under the two buttons, with no frame. The page draws it with
the frame of every button of the application (``:where(button)`` of app.css gives an inset
box-shadow of 1 px; ``#e77-box .e77-link`` resets the border but not that shadow), 32 px high, with
no inner margin: a framed button whose text touches its left edge. « Ne pas installer » shares
the class and the frame.
Expected: the link has no frame (no visible box-shadow, no border), as in the mockup.
"""

from __future__ import annotations

import re

import pytest
from playwright.sync_api import expect

from app import __version__, mise_a_jour
from test_e77_outils import Server, installer_bytes, publish, source

NEXT = "99.1"


@pytest.fixture(autouse=True)
def _fresh_process(monkeypatch):
    monkeypatch.setattr(mise_a_jour, "PROCESS", mise_a_jour._Process())
    yield


@pytest.fixture
def github(tmp_path, monkeypatch):
    running = Server(tmp_path / "tls")
    monkeypatch.setattr(mise_a_jour, "SOURCE", source(running))
    yield running
    running.close()


FRAME = """n => { const s = getComputedStyle(n);
  return {shadow: s.boxShadow, border: [s.borderTopWidth, s.borderRightWidth, s.borderBottomWidth, s.borderLeftWidth],
          decoration: s.textDecorationLine}; }"""


def visible_shadow(shadow: str) -> bool:
    if shadow == "none":
        return False
    # a shadow fully transparent draws nothing
    return not all(re.search(r"rgba\([^)]*,\s*0\)", part) for part in shadow.split("inset") if part.strip())


@pytest.mark.parametrize("theme", ["clair", "sombre"])
def test_ignore_this_version_is_an_underlined_link_without_frame(make_page, server, github, theme):
    publish(github, NEXT, installer_bytes())
    mise_a_jour.change_state(lambda s: s.__setitem__("last_auto", mise_a_jour.today()))
    mise_a_jour.check(mise_a_jour.SOURCE)
    page = make_page(server)
    if theme == "sombre":
        page.get_by_role("button", name="Changer de thème", exact=True).first.click()
    expect(page.locator("html")).to_have_attribute("data-theme", theme)
    page.get_by_role("navigation", name="Tâches").get_by_role("button", name="À propos", exact=True).click()
    expect(page.locator("#about-current-version")).to_have_text(__version__)
    link = page.locator("#e77-box").get_by_role("button", name="Ignorer cette version", exact=True)
    expect(link).to_be_visible()
    style = link.evaluate(FRAME)
    # precondition: it is the underlined text of the mockup
    assert style["decoration"] == "underline", style
    assert style["border"] == ["0px"] * 4, style
    assert not visible_shadow(style["shadow"]), f"a frame is drawn around the link: {style['shadow']}"

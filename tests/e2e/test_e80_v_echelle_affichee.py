"""Step 80, validator (recipe point 4): the facts are shown before the sending as they are written.

The window « Envoyer une remarque » is open when the scale of the screen changes (the window of
PurePDF moved to another screen, the scale of Windows changed): the line « Joindre » must say the
scale that goes with the remark. The clipboard and the programs outside are replaced by records.
"""

from __future__ import annotations

import pytest
from playwright.sync_api import expect

from app.engine import liens


@pytest.fixture(autouse=True)
def opened(monkeypatch):
    seen = []
    monkeypatch.setattr(liens, "_open_external", seen.append)
    return seen


def test_the_scale_written_is_the_scale_shown(page):
    page.evaluate("""() => { window.copied = [];
      navigator.clipboard.writeText = async (t) => { window.copied.push(t); }; }""")
    page.get_by_role("navigation", name="Tâches").get_by_role("button", name="À propos", exact=True).click()
    page.get_by_role("button", name="Envoyer une remarque", exact=True).click()
    dialog = page.get_by_role("dialog", name="Envoyer une remarque")
    expect(dialog.get_by_role("checkbox", name="affichage 100")).to_be_visible()
    dialog.get_by_role("textbox", name="Titre").fill("Le bouton ne répond pas")

    cdp = page.context.new_cdp_session(page)
    cdp.send("Emulation.setDeviceMetricsOverride",
             {"width": 1280, "height": 900, "deviceScaleFactor": 1.5, "mobile": False})
    page.wait_for_function("window.devicePixelRatio === 1.5")
    page.wait_for_timeout(300)
    shown = page.locator("#e80-join label").inner_text().strip()

    dialog.get_by_role("button", name="Copier", exact=True).click()
    page.wait_for_function("copied.length === 1")
    written = page.evaluate("copied[0]").split("\n")[-1]
    assert shown == "Joindre " + written

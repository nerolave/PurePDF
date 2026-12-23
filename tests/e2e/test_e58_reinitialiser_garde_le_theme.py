"""Step 58, amendment of the lead (2026-12-01, answer of the human of 2026-11-30): « Réinitialiser
toutes les options » leaves the theme as it is.

The accent, both backgrounds and the seven settings go back to their default; the light or dark theme
in place stays, on the page and in preferences.json (EDITEUR_PDF_PREFERENCES, a folder of the test),
and the question asked before no longer names the theme among what changes.
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path

import pytest
from playwright.sync_api import expect

from options_fenetre import ouvrir, rubrique
from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401 - autouse: never the real folder of the preferences


def preferences_file() -> Path:
    return Path(os.environ["EDITEUR_PDF_PREFERENCES"])


def stored_theme():
    try:
        return json.loads(preferences_file().read_text(encoding="utf-8")).get("theme")
    except (OSError, ValueError):
        return None


def wait_stored_theme(expected, timeout=10.0):
    deadline = time.monotonic() + timeout
    while stored_theme() != expected:
        assert time.monotonic() < deadline, f"preferences.json holds {stored_theme()!r}, {expected!r} expected"
        time.sleep(0.05)


@pytest.mark.parametrize("theme", ["sombre", "clair"])
def test_reset_all_keeps_the_theme_in_place(page, theme):
    asked = []
    page.on("dialog", lambda d: (asked.append(d.message), d.accept()))
    view = ouvrir(page, "Apparence")
    expect(view.get_by_role("button", name="Réinitialiser les options")).to_be_visible()
    if page.evaluate("document.documentElement.dataset.theme") != theme:
        page.evaluate("document.getElementById('btn-theme').click()")   # the window makes the rail inert
    page.wait_for_function("(t) => document.documentElement.dataset.theme === t", arg=theme)
    if theme == "sombre":
        wait_stored_theme("sombre")
    view.get_by_role("radio", name="Rose").check()
    rubrique(page, "Ouverture des documents")
    view.get_by_role("combobox", name="Zoom à l'ouverture").select_option(label="Largeur de la page")
    page.wait_for_function("Editor.reglage('zoom_ouverture') === 'largeur'")

    view.get_by_role("button", name="Réinitialiser les options").click()
    expect(page.locator("#messages .message.success").last).to_contain_text("Toutes les options sont revenues")
    page.wait_for_timeout(500)   # a theme click would have been sent by now

    assert page.evaluate("document.documentElement.dataset.theme") == theme
    assert stored_theme() in ((theme,) if theme == "sombre" else ("clair", None)), stored_theme()
    assert page.evaluate("document.documentElement.dataset.accent") == "bleu-electrique"
    assert page.evaluate("Editor.reglage('zoom_ouverture')") == "100"
    rubrique(page, "Apparence")
    expect(view.get_by_role("radio", name="Sombre" if theme == "sombre" else "Clair", exact=True)).to_be_checked()
    question = [m for m in asked if "Réinitialiser toutes les options\u00a0?" in m]
    assert question, asked
    assert "thème" not in question[0].lower(), question[0]

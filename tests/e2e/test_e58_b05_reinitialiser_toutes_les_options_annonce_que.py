"""Step 58, t2 security: « Réinitialiser toutes les options » says every option is back to its default
when the server refused to write them.

Defect: app/static/options.js, resetAll(), ignores the answer of setReglages() (false when the write of
the settings is refused) and of the write of the appearance, and always ends on the success message
« Toutes les options sont revenues à leur réglage d'origine. ». Here options.json is read-only (Windows
refuses its replacement, the route answers options_write_failed): the settings stay those stored, the
view reads them again and shows them, and the last message still says that everything went back.

Expected (recette point 7, « remet chaque réglage de la vue à son défaut »): when the settings could not
be written, no message says they were; the error message alone, or a message that says what stayed.
"""

from __future__ import annotations

import json
import os
import stat
from pathlib import Path

import httpx
from playwright.sync_api import expect

from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401 - autouse: never the real folder of the preferences

SUCCESS = "Toutes les options sont revenues à leur réglage d'origine"
STORED = {"demander_portee": False, "zoom_ouverture": "page"}


class Precondition(Exception):
    """A precondition of the test failed: never the expected failure of the defect."""


def exiger(condition: bool, message: str) -> None:
    if not condition:
        raise Precondition(message)


def _prefs() -> Path:
    return Path(os.environ["EDITEUR_PDF_PREFERENCES"]).parent


def test_reset_all_never_says_done_when_the_settings_could_not_be_written(page, server):
    r = httpx.put(server.url + "/api/options/reglages", json=STORED, headers=server.headers(), timeout=10,
                  trust_env=False)
    exiger(r.status_code == 200, r.text)
    page.reload()
    page.wait_for_function("window.Editor && Editor.reglage && Editor.reglage('demander_portee') === false")
    store = _prefs() / "options.json"
    os.chmod(store, stat.S_IREAD)
    try:
        # precondition, read apart: the server now refuses every write of the settings, the file stays
        r = httpx.put(server.url + "/api/options/reglages", json={"rappel_obligatoires": False},
                      headers=server.headers(), timeout=10, trust_env=False)
        exiger(r.status_code == 422 and r.json()["error"] == "options_write_failed", r.text)
        exiger(json.loads(store.read_text(encoding="utf-8"))["reglages"] == STORED, "options.json changed")

        page.on("dialog", lambda d: d.accept())
        page.get_by_role("navigation", name="Tâches").get_by_role("button", name="Options", exact=True).click()
        view = page.locator("#panel-slot")
        expect(view.get_by_role("button", name="Réinitialiser les options")).to_be_visible()
        # every message of the page, kept as said (Editor.notify itself still shows it)
        page.evaluate("""() => { window.__e58said = []; const said = Editor.notify;
          Editor.notify = function (kind, text) { window.__e58said.push([kind, String(text)]);
                                                  return said.apply(this, arguments); }; }""")
        view.get_by_role("button", name="Réinitialiser les options").click()
        page.wait_for_function("""() => window.__e58said.some(([k, t]) => k === 'error'
                                    && t.startsWith("Le réglage n'a pas pu être enregistré"))""")
        # the view read the stored settings again after the refusal: they are not the defaults
        page.wait_for_function("Editor.reglage('demander_portee') === false && Editor.reglage('zoom_ouverture') === 'page'")
        page.wait_for_timeout(1500)   # resetAll() ends right after the refusal is read
        exiger(not view.get_by_role("checkbox", name="Choisir les pages à imprimer").is_checked(),
               "the view shows the defaults")
        exiger(json.loads(store.read_text(encoding="utf-8"))["reglages"] == STORED, "options.json changed")
        said = page.evaluate("window.__e58said")
        assert not any(kind == "success" and text.startswith(SUCCESS) for kind, text in said), (
            f"the settings stayed {STORED} (options.json, and the view shows them), yet the page said: {said}")
    finally:
        os.chmod(store, stat.S_IREAD | stat.S_IWRITE)

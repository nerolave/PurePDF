"""Step 58, recette points 2, 3, 6 and 9 in Chromium: « Fichiers récents », « Copie de secours » and
« Signature et mentions ».

« Garder les fichiers récents » is the setting of the home screen (step 47, POST /api/recents/keep):
the view asks the same question as « Ne plus garder », and the view and the home screen stay in
agreement without a reload. « Proposer de rouvrir la dernière session au lancement » unticked, the
home screen offers no session. Turning « Copie de secours » off, after a question that says it, throws
the copies left. « Signature et mentions » says only what exists, and forgets each after a question.
The folder of the preferences is the one of the test (tests/e2e/conftest.py): never the real one.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import httpx
from playwright.sync_api import expect

from fixtures import e02_pdfs as f
from options_fenetre import fenetre, fermer, ouvrir
from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401 - autouse: never the real folder of the preferences

STOP = "Ne plus garder les fichiers récents\u00a0? La liste, les fichiers épinglés et la dernière session"


def prefs() -> Path:
    return Path(os.environ["EDITEUR_PDF_PREFERENCES"]).parent


def view(page):
    return fenetre(page)


def open_view(page, name="Ouverture des documents"):
    ouvrir(page, name)


def keep_box(page):
    return view(page).get_by_role("checkbox", name="Garder les fichiers récents", exact=True)


def a_recent(page, tmp_path, ui):
    path = tmp_path / "rapport.pdf"
    path.write_bytes(f.words_pdf())
    page.evaluate("(p) => Editor._openPath(p)", str(path))
    ui.wait_open(page, "rapport.pdf", 5)
    page.evaluate("Editor.closeDocument()")
    expect(page.locator("#rc-forget")).to_be_visible()
    return path


def test_the_view_and_the_home_screen_stay_in_agreement(page, tmp_path, ui):
    a_recent(page, tmp_path, ui)
    asked = []
    page.on("dialog", lambda d: (asked.append(d.message), d.accept()))
    open_view(page)
    expect(keep_box(page)).to_be_checked()
    keep_box(page).uncheck()
    # the same question as « Ne plus garder » of the home screen
    expect(page.locator("#rc-keep")).to_be_visible()
    assert len(asked) == 1 and asked[0].startswith(STOP)
    expect(page.locator("#empty-state")).to_contain_text("Les fichiers récents ne sont pas gardés.")
    expect(keep_box(page)).not_to_be_checked()
    # « Garder les fichiers récents » of the home screen: the view follows without a reload
    page.evaluate("document.getElementById('rc-keep').click()")   # behind the window
    expect(keep_box(page)).to_be_checked()
    expect(page.locator("#rc-keep")).to_have_count(0)


def test_the_home_screen_stop_is_followed_by_the_view(page, tmp_path, ui):
    a_recent(page, tmp_path, ui)
    page.on("dialog", lambda d: d.accept())
    open_view(page)
    page.evaluate("document.getElementById('rc-forget').click()")   # behind the window
    expect(page.locator("#rc-keep")).to_be_visible()
    expect(keep_box(page)).not_to_be_checked()


def test_a_question_refused_keeps_the_recents(page, tmp_path, ui):
    a_recent(page, tmp_path, ui)
    page.on("dialog", lambda d: d.dismiss())
    open_view(page)
    keep_box(page).click()   # the question refused: the box comes back at once
    expect(keep_box(page)).to_be_checked()
    expect(page.locator("#rc-forget")).to_be_visible()
    r = page.evaluate("""async () => (await fetch('/api/recents/keep', {headers: {'X-Editor-Token':
      new URLSearchParams(location.hash.slice(1)).get('token')}})).json()""")
    assert r == {"kept": True}


def _session(server, path):
    r = httpx.post(server.url + "/api/recents/session", json={"paths": [str(path)]}, headers=server.headers(),
                   timeout=10, trust_env=False)
    assert r.status_code == 200, r.text


def test_the_session_is_not_offered_when_unticked(make_page, server, tmp_path):
    path = tmp_path / "gamma.pdf"
    path.write_bytes(f.words_pdf())
    _session(server, path)
    r = httpx.put(server.url + "/api/options/reglages", json={"rouvrir_session": False}, headers=server.headers(),
                  timeout=10, trust_env=False)
    assert r.status_code == 200
    page = make_page(server)   # the next launch: the session left becomes the one offered
    page.wait_for_function("Editor.reglage('rouvrir_session') === false")
    page.wait_for_timeout(500)
    expect(page.locator("#rc-session")).to_have_count(0)
    # ticked again in the view: offered at once, without a reload
    open_view(page)
    view(page).get_by_role("checkbox", name="Rouvrir la dernière session").check()
    fermer(page)
    expect(page.get_by_role("button", name="Rouvrir les onglets de la dernière session")).to_be_visible()


def test_by_default_the_session_is_offered(make_page, server, tmp_path):
    path = tmp_path / "gamma.pdf"
    path.write_bytes(f.words_pdf())
    _session(server, path)
    page = make_page(server)
    expect(page.get_by_role("button", name="Rouvrir les onglets de la dernière session")).to_be_visible()


# ---- « Copie de secours » -------------------------------------------------------------------

LEFT = "0123456789abcdef"


def _left_copy(page) -> Path:
    # the page looks for the copies left once, at its opening: laid before that answer, this one would
    # be proposed in a window over the page
    page.wait_for_function("performance.getEntriesByType('resource')"
                           ".some((e) => e.name.endsWith('/api/secours') && e.responseEnd > 0)")
    where = prefs() / "secours"
    where.mkdir(parents=True, exist_ok=True)
    (where / f"{LEFT}.pdf").write_bytes(f.words_pdf())
    (where / f"{LEFT}.json").write_text(json.dumps({"name": "laisse.pdf", "path": None, "saved": "2026-12-01T08:00:00",
                                                    "encrypted": False}), encoding="utf-8")
    return where


def test_turning_the_copy_off_throws_the_copies_left_after_a_question(page):
    where = _left_copy(page)
    asked = []
    page.on("dialog", lambda d: (asked.append(d.message), d.accept()))
    open_view(page, "Enregistrement et impression")
    box = view(page).get_by_role("combobox", name="Copie de secours")
    box.select_option(label="Jamais")
    expect(page.locator("#messages .message.success").last).to_contain_text("Copie de secours coupée")
    assert len(asked) == 1 and "copies de secours qui restent sur ce PC sont effacées" in asked[0]
    assert not (where / f"{LEFT}.pdf").exists() and not (where / f"{LEFT}.json").exists()
    assert page.evaluate("Editor.reglage('secours')") is False
    # step 59: the list says « Jamais » while the copy is off; a duration turns it on again
    expect(box).to_have_value("0")
    box.select_option(label="1 min")
    page.wait_for_function("Editor.reglage('secours') === true && Editor.reglage('secours_intervalle') === 60")


def test_a_question_refused_keeps_the_copy_and_the_copies_left(page):
    where = _left_copy(page)
    page.on("dialog", lambda d: d.dismiss())
    open_view(page, "Enregistrement et impression")
    box = view(page).get_by_role("combobox", name="Copie de secours")
    box.select_option(label="Jamais")   # the question refused: the list comes back at once
    expect(box).to_have_value("30")
    page.wait_for_timeout(300)
    assert (where / f"{LEFT}.pdf").exists()
    assert page.evaluate("Editor.reglage('secours')") is True


# ---- « Signature et mentions » ------------------------------------------------------------------

def _keeps(page):
    folder = prefs()
    (folder / "signature_gardee.json").write_text(json.dumps({"kind": "draw", "format": "png", "width": 120,
                                                              "height": 40}), encoding="utf-8")
    (folder / "signature_gardee.png").write_bytes(f.png_image(120, 40))
    page.evaluate("""async () => {
      const h = {'X-Editor-Token': new URLSearchParams(location.hash.slice(1)).get('token'), 'Content-Type': 'application/json'};
      for (const text of ['Lu et approuvé', 'Bon pour accord']) {
        await fetch('/api/mentions', {method: 'POST', headers: h, body: JSON.stringify({text})});
      }
      await fetch('/api/mentions/style', {method: 'PUT', headers: h, body: JSON.stringify({font: 'cour', size: 14, color: '#112233'})});
    }""")


def test_the_view_says_what_is_kept_never_the_image_nor_the_text(page):
    _keeps(page)
    open_view(page, "Gardé sur ce PC")
    sec = view(page).get_by_role("tabpanel")
    expect(sec.locator("#e58-forget-signature-state")).to_have_text("Une signature est gardée sur ce PC.")
    expect(sec.locator("#e58-forget-mentions-state")).to_have_text("2 mentions sont gardées sur ce PC.")
    expect(sec.locator("#e58-forget-style-state")).to_have_text("Un style de l'outil « Texte » est retenu.")
    assert sec.locator("img, canvas").count() == 0
    text = sec.inner_text()
    assert "Lu et approuvé" not in text and "Bon pour accord" not in text


def test_each_is_forgotten_after_a_question(page):
    _keeps(page)
    asked = []
    page.on("dialog", lambda d: (asked.append(d.message), d.accept()))
    open_view(page, "Gardé sur ce PC")
    view(page).get_by_role("button", name="Oublier la signature").click()
    expect(view(page).locator("#e58-forget-signature-state")).to_have_text("Aucune signature n'est gardée.")
    assert not (prefs() / "signature_gardee.json").exists() and not (prefs() / "signature_gardee.png").exists()
    # the signature of this tab is forgotten too: test_the_window_signature_of_the_tab_forgets_it_too
    view(page).get_by_role("button", name="Oublier les mentions").click()
    expect(view(page).locator("#e58-forget-mentions-state")).to_have_text("Aucune mention n'est gardée.")
    view(page).get_by_role("button", name="Oublier le style").click()
    expect(view(page).locator("#e58-forget-style-state")).to_have_text("Aucun style de l'outil « Texte » n'est retenu.")
    assert not (prefs() / "style_texte.json").exists()
    assert page.evaluate("[EditorTexte.choice.font, EditorTexte.choice.size]") != ["cour", 14]
    assert [m.split("\u00a0?")[0] for m in asked] == ["Oublier la signature gardée", "Oublier toutes les mentions gardées",
                                                 "Oublier le style retenu de l'outil « Texte »"]
    for name in ("Oublier la signature", "Oublier les mentions", "Oublier le style"):
        expect(view(page).get_by_role("button", name=name)).to_be_disabled()


def test_the_window_signature_of_the_tab_forgets_it_too(page, ui):
    """B01: after « Oublier la signature », the tab that had read the kept signature no longer
    offers it in its window « Signature » (signature_gardee.js reads it once, at the load)."""
    _keeps(page)
    page.reload()
    page.wait_for_function("window.Editor && Editor.ready")
    page.evaluate("Editor.ready")
    f.open_doc(page, f.words_pdf(), "a.pdf")
    page.wait_for_function("!!Editor.state.doc")
    # precondition: the tab read the kept signature, its window « Signature » offers it
    dialog = ui.signature_tab(page, "Dessiner")
    expect(dialog.get_by_role("group", name="Signature gardée")).to_be_visible()
    dialog.get_by_role("button", name="Annuler").click()
    expect(dialog).to_have_count(0)

    page.on("dialog", lambda d: d.accept())
    open_view(page, "Gardé sur ce PC")
    view(page).get_by_role("button", name="Oublier la signature").click()
    expect(view(page).locator("#e58-forget-signature-state")).to_have_text("Aucune signature n'est gardée.")
    page.wait_for_timeout(300)
    fermer(page)
    dialog = ui.signature_tab(page, "Dessiner")
    page.wait_for_timeout(300)   # opened() of signature_gardee.js adds its group once the window shows
    expect(dialog.get_by_role("group", name="Signature gardée")).to_have_count(0)
    expect(dialog.get_by_role("radio")).to_have_count(0)
    expect(dialog.get_by_label("Garder cette signature pour les prochaines fois")).not_to_be_checked()


def test_a_question_refused_forgets_nothing(page):
    _keeps(page)
    page.on("dialog", lambda d: d.dismiss())
    open_view(page, "Gardé sur ce PC")
    view(page).get_by_role("button", name="Oublier la signature").click()
    view(page).get_by_role("button", name="Oublier les mentions").click()
    page.wait_for_timeout(300)
    assert (prefs() / "signature_gardee.json").exists()
    expect(view(page).locator("#e58-forget-mentions-state")).to_have_text("2 mentions sont gardées sur ce PC.")

"""Step 68 in Chromium, the real chain (page, server, engine): the JavaScript of a PDF.

The form of the tests carries the three kinds of scripts of the form of the human (product,
difference, ratio; tests/fixtures/e68_pdfs.py). Blocked, the banner tells « 3 calculs
automatiques » and none of the three values appears; « Activer les calculs » runs them by the
JavaScript of MuPDF: « 9 000 € », « 1 500 € », « 4,80 % » on the page (recette 68, points 2, 4
and 9). The negative control of the step: without the calculations, these values never show.
« Détails » lists each script, the red banner of a script of output has no activation and its
output is refused with a message, the lock of « Protection » toggles, « Options » holds the
default, and the choice comes back with the same file (points 3, 5, 6).
"""

from __future__ import annotations

import pymupdf
from playwright.sync_api import expect

from options_fenetre import ouvrir

from fixtures import e68_pdfs as f

CLEAN = "Ce PDF contient 3 calculs automatiques, rien qui sorte du fichier."


def _open(page, ui, data, name="recueil.pdf"):
    ui.open_bytes(page, name, data)
    ui.wait_open(page, name, 1)
    page.wait_for_function("document.querySelectorAll('#form-layer .e08f-field').length > 5")


def _type(page, values):
    layer = page.locator("#form-layer")
    for name, value in values.items():
        field = layer.get_by_label(name, exact=True)
        field.fill(value)
        field.press("Enter")
        page.wait_for_function("([n, v]) => Editor.api('/api/overlay/fields').then((r) => "
                               "r.fields.some((x) => x.name === n && x.value === v))", arg=[name, value])


def _shown(page, name):
    return page.locator("#form-layer").get_by_label(name, exact=True)


def test_blocked_then_activated_the_page_shows_9000_1500_and_4_80(page, ui):
    _open(page, ui, f.human_scripts_pdf())
    banner = page.locator("#js-banner")
    expect(banner).to_be_visible()
    expect(page.locator("#js-banner-text")).to_have_text(CLEAN)
    expect(banner.get_by_role("button")).to_have_text(["Activer les calculs", "Détails", "Laisser bloqué"])
    _type(page, f.VALUES)
    page.wait_for_timeout(300)
    for name in f.OUTPUTS:
        expect(_shown(page, name)).to_have_value("")
    banner.get_by_role("button", name="Activer les calculs").click()
    for name, value in f.EXPECTED.items():
        expect(_shown(page, name)).to_have_value(value)
    expect(banner).to_be_hidden()
    expect(page.locator(".message.success", has_text="JavaScript autorisé pour ce fichier")).to_have_count(1)
    # a change of a field computes again
    _type(page, {"produit_b4_l3": "2000"})
    expect(_shown(page, "produit_b4_l4")).to_have_value("12 000 €")


def test_details_list_each_script_with_its_class_trigger_field_and_first_lines(page, ui):
    _open(page, ui, f.human_scripts_pdf())
    page.locator("#js-banner").get_by_role("button", name="Détails").click()
    items = page.locator("#js-details-list .js-item")
    expect(items).to_have_count(3)
    first = items.first
    expect(first.locator(".js-class")).to_have_text("Calcul")
    expect(first.locator(".js-where")).to_have_text("calcul, champ « produit_b4_l4 », page 1")
    expect(first.locator(".js-reason")).to_have_text("Calcule ou met en forme une valeur, sans rien faire d'autre.")
    expect(first.locator(".js-code")).to_contain_text("var d=this;function lire(n)")
    # read only: nothing ran, no value appeared
    _type(page, f.VALUES)
    expect(_shown(page, "produit_b4_l4")).to_have_value("")


def test_a_red_banner_has_no_activation_and_an_output_stays_refused(page, ui):
    _open(page, ui, f.output_pdf(), name="sortie.pdf")
    banner = page.locator("#js-banner")
    expect(banner).to_have_class("banner js-danger")
    expect(page.locator("#js-banner-text")).to_have_text(
        "Ce PDF contient 1 script qui peut faire sortir des données du fichier. Lisez les détails avant de l'activer.")
    expect(banner.get_by_role("button")).to_have_text(["Détails", "Laisser bloqué"])
    banner.get_by_role("button", name="Détails").click()
    expect(page.locator("#js-details-list .js-item.js-output .js-reason")).to_have_text(
        "Peut faire sortir des données du fichier\u00a0: envoi du formulaire (submitForm).")
    page.locator("#js-details-activate").click()
    expect(banner).to_be_hidden()
    _type(page, f.VALUES)
    expect(_shown(page, "produit_b4_l4")).to_have_value("9 000 €")
    expect(page.locator(".message.info", has_text="Message du PDF\u00a0: Bonjour du PDF").first).to_be_visible()
    expect(page.locator(".message.warning", has_text="Action du PDF refusée («\u00a0adresse web\u00a0»)").first).to_be_visible()
    expect(page.locator(".message.warning", has_text="Action du PDF refusée («\u00a0envoi du formulaire\u00a0»)").first).to_be_visible()


def test_the_lock_of_protection_toggles_and_leave_blocked_hides_the_banner(page, ui):
    _open(page, ui, f.human_scripts_pdf())
    page.locator("#js-banner").get_by_role("button", name="Laisser bloqué").click()
    expect(page.locator("#js-banner")).to_be_hidden()
    ui.open_task(page, "Protection")
    lock = page.locator("#protection-javascript")
    expect(lock).to_have_text("JavaScript bloqué")
    expect(lock.locator("use")).to_have_attribute("href", "#i-lock")
    lock.click()
    expect(lock).to_have_text("JavaScript autorisé")
    expect(lock.locator("use")).to_have_attribute("href", "#i-unlock")
    _type(page, f.VALUES)
    expect(_shown(page, "ecart_b5_l3_inv1")).to_have_value("1 500 €")
    lock.click()
    expect(lock).to_have_text("JavaScript bloqué")
    _type(page, {"ecart_b5_l2_inv1": "4000"})
    page.wait_for_timeout(300)
    expect(_shown(page, "ecart_b5_l3_inv1")).to_have_value("1 500 €")  # no longer computed


def test_the_same_file_opens_allowed_and_options_hold_the_default(page, ui, tmp_path):
    data = f.human_scripts_pdf()
    _open(page, ui, data)
    page.locator("#js-banner").get_by_role("button", name="Activer les calculs").click()
    expect(page.locator("#js-banner")).to_be_hidden()
    _open(page, ui, data, name="encore.pdf")
    page.wait_for_function("window.EditorJavascript.state() && window.EditorJavascript.state().open_id")
    page.wait_for_timeout(300)
    expect(page.locator("#js-banner")).to_be_hidden()
    assert page.evaluate("window.EditorJavascript.state().allowed") is True
    # another content asks again
    other = pymupdf.open("pdf", data)
    other.set_metadata({"title": "changé"})
    _open(page, ui, other.tobytes(), name="autre.pdf")
    expect(page.locator("#js-banner")).to_be_visible()
    # Options: « Bloqué » at the first launch
    ouvrir(page, "Sécurité et mises à jour")
    choice = page.get_by_label("JavaScript des PDF")
    expect(choice).to_have_value("bloque")
    choice.select_option("autorise")
    page.wait_for_function("Editor.api('/api/javascript/defaut').then((r) => r.defaut === 'autorise')")

"""Step 93, the window « Retour à l'original » (recette 93), by Playwright without a real window: the true
server, its child processes and the recognition of the text. The clipboard is replaced in the page."""

from __future__ import annotations

import os
import re

import pymupdf
import pytest
from playwright.sync_api import expect

from app.engine import index_biffage
from fixtures import e02_pdfs as f, e05_pdfs, e92_pdfs as pdfs
from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401 - autouse: never the real folder
from test_e93_moteur import CODES, NAMES, OTHER, VALUES, chart, index_of, tight

SHOTS = os.environ.get("EDITOR_SHOTS")
SECRET = "Mot de passe 93 !"
ANSWER = "Mme Alvane Modèle détient le compte 100001 et le contrat 100002.\nRéférence 1000012, sans changement."
pytestmark = pytest.mark.skipif(e05_pdfs.tessdata_dir() is None, reason="no tessdata")


@pytest.fixture(autouse=True)
def tessdata(monkeypatch):
    monkeypatch.setenv("EDITEUR_PDF_TESSDATA", str(e05_pdfs.tessdata_dir()))


@pytest.fixture(autouse=True)
def nothing_told(page):
    """No value in the console nor in an address; and never the clipboard of the PC."""
    told = []
    page.on("console", lambda m: told.append(m.text))
    page.on("request", lambda r: told.append(r.url))
    page.evaluate("() => { window.copied = []; navigator.clipboard.writeText = async (t) => { window.copied.push(t); }; }")
    yield
    assert not [t for t in told if re.search("ernolle|14328|Alvane|10000[12]", t, re.I)]


def _shot(page, name):
    if SHOTS:
        page.screenshot(path=os.path.join(SHOTS, name + ".png"))


def _theme(page, theme):
    if page.evaluate("document.documentElement.dataset.theme") != theme:
        page.locator("#btn-theme").click()


def _open(page, tmp_path, data, name="Réponse.pdf"):
    path = tmp_path / name
    path.write_bytes(data)
    page.evaluate("p => Editor._openPath(p)", str(path))
    expect(page.locator("#doc-name")).to_have_text(path.name)
    return path


def _back(page):
    page.locator("#btn-save-menu").click()
    page.locator("#btn-save-back").click()
    expect(page.locator("#back")).to_be_visible(timeout=20_000)


def _rows(page):
    """[(ticked, found, true value, count, « À vérifier »)]"""
    return page.locator("#back tbody tr[data-row]").evaluate_all("""(all) => all.map((tr) => [tr.querySelector("input").checked,
        tr.cells[1].firstChild.data, tr.cells[2].textContent, Number(tr.cells[3].textContent), tr.cells[4].textContent !== ""])""")


def _found(page, n):
    expect(page.locator("#back tbody tr[data-row]")).to_have_count(n, timeout=60_000)
    return _rows(page)


def _answer(*lines) -> bytes:
    with pymupdf.open() as doc:
        page = doc.new_page()
        for k, text in enumerate(lines):
            page.insert_text((60, 80 + 24 * k), text, fontsize=11)
        return doc.tobytes()


@pytest.mark.parametrize("theme", ["clair", "sombre"])
def test_the_window_of_the_mock_up_and_the_copy(page, tmp_path, theme):
    _theme(page, theme)
    ident = index_of("Dossier Exemple")
    kept = (index_biffage.folder() / f"{ident}.index").read_bytes()
    path = _open(page, tmp_path, _answer("Synthèse pour Mme Alvane Modèle, conseillée par Corvin Canevas", "Compte 100001",
                                         "Le compte 100001 progresse, le contrat 100002 recule", "Modèle de calcul"))
    before = path.read_bytes()
    _back(page)
    window = page.get_by_role("dialog", name="Retour à l'original")
    expect(window).to_contain_text("Les valeurs d'exemple redeviennent les vraies, dans une copie. Le document ouvert ne change pas.")
    expect(window).to_contain_text("La copie contiendra de vraies données\u00a0: ne la donnez pas à une IA.")
    assert _found(page, 5) == [
        [True, "Mme Alvane Modèle", "Mme Claire Vernolle", 1, False], [True, "Corvin Canevas", "Paul Durand", 1, False],
        [True, "100001", "14328", 2, False], [True, "100002", "0009-4477-12", 1, False], [False, "Modèle", "Vernolle", 1, True]]
    expect(page.locator("#back-indexes option:checked")).to_have_text("Dossier Exemple")
    expect(window.locator("tr").filter(has_text="À vérifier")).to_contain_text("Peut être un mot ordinaire")
    expect(page.locator("#back-ok")).to_be_focused()
    _shot(page, "fenetre-document-" + theme)
    page.get_by_role("checkbox", name="100002").uncheck()
    page.locator("#back-ok").click()
    expect(page.get_by_label("Chemin du fichier")).to_have_value(re.compile(r"Réponse \(vraies valeurs\)\.pdf$"))
    out = tmp_path / "copie.pdf"
    f.answer_path(page, out)
    done = page.locator("#back-done")
    expect(done).to_be_visible(timeout=60_000)
    expect(done).to_contain_text("4 passages convertis. Cette copie contient de vraies données\u00a0: ne la donnez pas à une IA.")
    expect(done).to_contain_text("2 lignes décochées gardent leur valeur d'exemple.")
    _shot(page, "copie-creee-" + theme)
    text = tight(out.read_bytes())
    assert text.count("14328") == 2 and "100002" in text and "ClaireVernolle" in text and "Modèledecalcul" in text
    assert path.read_bytes() == before and (index_biffage.folder() / f"{ident}.index").read_bytes() == kept
    expect(page.locator("#doc-name")).to_have_text("Réponse.pdf")
    expect(page.locator("#back tbody")).to_have_text("")                 # nothing stays in the page
    done.get_by_role("button", name="Ouvrir la copie").click()
    expect(page.locator("#doc-name")).to_have_text("copie.pdf")


@pytest.mark.parametrize("theme", ["clair", "sombre"])
def test_a_pasted_text_is_converted_and_copied(page, theme):
    """Without a document, from the palette."""
    _theme(page, theme)
    index_of("Dossier Exemple")
    page.keyboard.press("Control+k")
    page.keyboard.type("original")
    page.keyboard.press("Enter")
    window = page.locator("#back")
    expect(window).to_be_visible()
    expect(page.locator("#back-document")).to_be_disabled()
    area = page.get_by_label("Texte à convertir")
    expect(area).to_be_focused()
    expect(window).to_contain_text("Collez un texte pour voir les valeurs retrouvées.")
    expect(page.locator("#back-ok")).to_be_disabled()
    area.fill(ANSWER)
    assert _found(page, 3) == [[True, "Mme Alvane Modèle", "Mme Claire Vernolle", 1, False], [True, "100001", "14328", 1, False],
                               [True, "100002", "0009-4477-12", 1, False]]
    _shot(page, "fenetre-texte-" + theme)
    page.get_by_role("button", name="Convertir le texte").click()
    result = page.get_by_role("textbox", name="Texte converti")
    expect(result).to_have_value("Mme Claire Vernolle détient le compte 14328 et le contrat 0009-4477-12.\n"
                                 "Référence 1000012, sans changement.")
    expect(page.locator("#back-copy")).to_be_focused()
    page.keyboard.press("Enter")
    expect(page.locator("#back-copied")).to_have_text("Texte copié.")
    _shot(page, "texte-converti-" + theme)
    assert page.evaluate("window.copied") == [result.input_value()]
    page.locator("#back-given").get_by_role("button", name="Fermer").click()
    expect(area).to_have_value(ANSWER)                    # another box may still be ticked
    expect(page.locator("#back-result")).to_have_value("")
    page.keyboard.press("Escape")
    expect(window).to_be_hidden()
    expect(area).to_have_value("")


def test_the_clipboard_refused_leaves_the_text_selected(page):
    index_of("Dossier Exemple")
    page.evaluate("() => { navigator.clipboard.writeText = async () => { throw new Error('held'); }; Editor.retour(); }")
    page.get_by_label("Texte à convertir").fill(ANSWER)
    _found(page, 3)
    page.locator("#back-ok").click()
    page.locator("#back-copy").click()
    expect(page.locator("#back-copied")).to_contain_text("Ctrl+C")
    result = page.get_by_role("textbox", name="Texte converti")
    expect(result).to_be_focused()
    assert result.evaluate("(a) => a.selectionEnd - a.selectionStart === a.value.length")


def test_a_picture_with_a_chart(page, tmp_path):
    index_of("Dossier Exemple")
    _open(page, tmp_path, chart("100001", "100002"), "Graphique.pdf")
    _back(page)
    expect(page.locator("#back tbody tr[data-row]").first).to_be_visible(timeout=60_000)
    rows = _rows(page)
    assert [True, "100001", "14328", 6, False] in rows and sum(r[3] for r in rows) == 11
    assert all(r[0] is not r[4] for r in rows)            # ticked, or to be checked
    for box in page.locator("#back tbody input").all():
        box.check()
    _shot(page, "fenetre-graphique")
    page.locator("#back-ok").click()
    out = tmp_path / "copie.pdf"
    f.answer_path(page, out)
    expect(page.locator("#back-done")).to_be_visible(timeout=90_000)
    expect(page.locator("#back-done")).to_contain_text("Converties en image\u00a0: page 1.")
    assert tight(out.read_bytes()).count("14328") == 6
    page.locator("#back-open").click()
    expect(page.locator("#doc-name")).to_have_text("copie.pdf")
    page.wait_for_timeout(800)
    _shot(page, "graphique-converti")


def test_the_index_of_another_folder_says_so_and_offers_the_right_one(page):
    index_of("Dossier Exemple")
    other = index_of("Dossier Voisin", OTHER[1], OTHER[0])
    page.evaluate("Editor.retour()")
    page.get_by_label("Texte à convertir").fill(ANSWER)
    _found(page, 3)
    page.locator("#back-indexes").select_option(other)
    window = page.locator("#back")
    expect(window).to_contain_text("Cet index n'est pas celui de ce texte.")
    expect(window).to_contain_text("L'index « Dossier Exemple » correspond.")
    expect(page.locator("#back-ok")).to_be_disabled()
    _shot(page, "autre-index")
    page.get_by_role("button", name="Choisir cet index").click()
    _found(page, 3)
    page.get_by_label("Texte à convertir").fill("Bonjour, rien à signaler.")
    expect(window).to_contain_text("Aucune valeur de cet index dans ce texte.")


def test_numbers_that_prove_no_index_come_unticked(page):
    mine = index_of("Dossier Exemple")
    index_of("Dossier Voisin", OTHER[1], OTHER[0])
    page.evaluate("Editor.retour()")
    page.get_by_label("Texte à convertir").fill("Compte 100001")
    window = page.locator("#back")
    expect(window).to_contain_text("Choisissez l'index qui a servi à biffer.")
    page.locator("#back-indexes").select_option(mine)
    assert _found(page, 1) == [[False, "100001", "14328", 1, True]]
    expect(window).to_contain_text("Rien ne prouve que cet index est le bon")
    _shot(page, "index-incertain")
    expect(page.locator("#back-ok")).to_be_disabled()
    box = page.get_by_role("checkbox", name="100001")
    box.focus()
    page.keyboard.press("Enter")                          # ticks, never converts
    expect(box).to_be_checked()
    expect(page.locator("#back-given")).to_be_hidden()
    expect(page.locator("#back-ok")).to_be_enabled()


def test_two_values_for_one_place_are_ticked_one_at_a_time(page):
    from test_e93_moteur import value

    index_of("Dossier Exemple", [*VALUES, value("compte", "55555", "100009"), value("telephone", "0155555555", "100009")],
             (*NAMES, *CODES))
    page.evaluate("Editor.retour()")
    page.get_by_label("Texte à convertir").fill("Mme Alvane Modèle, 100009")
    rows = _found(page, 3)
    assert [r[0] for r in rows] == [True, False, False] and {r[1] for r in rows[1:]} == {"100009"}
    boxes = page.locator("#back tbody input")
    boxes.nth(1).check()
    boxes.nth(2).check()
    assert [r[0] for r in _rows(page)] == [True, False, True]
    _shot(page, "deux-valeurs")


def test_the_password_of_an_index_is_asked_once(page):
    ident = index_of("Dossier Fermé", password=SECRET)
    page.evaluate("Editor.retour()")
    area = page.get_by_label("Texte à convertir")
    area.fill(ANSWER)
    expect(page.locator("#back")).to_contain_text("Choisissez l'index qui a servi à biffer.")
    ask = page.locator("#biff-ask")
    page.locator("#back-indexes").select_option(ident)
    ask.get_by_label("Mot de passe de l'index", exact=True).fill("Autre chose")
    ask.get_by_role("button", name="Ouvrir").click()
    expect(ask.get_by_role("alert")).to_have_text("Ce n'est pas le mot de passe de cet index.")
    ask.get_by_role("button", name="Annuler").click()
    expect(ask).to_be_hidden()
    expect(page.locator("#back-indexes")).to_have_value("")
    page.locator("#back-indexes").select_option(ident)
    ask.get_by_label("Mot de passe de l'index", exact=True).fill(SECRET)
    _shot(page, "mot-de-passe")
    ask.get_by_role("button", name="Ouvrir").click()
    _found(page, 3)
    area.fill("Compte 100001 de Mme Alvane Modèle")       # typed on: not asked again
    _found(page, 2)
    expect(ask).to_be_hidden()


def test_no_index_on_this_pc(page, tmp_path):
    _open(page, tmp_path, _answer("Compte 100001"))
    _back(page)
    expect(page.locator("#back")).to_contain_text("Aucun index sur ce PC.")
    expect(page.locator("#back-ok")).to_be_disabled()
    expect(page.locator("#back-indexes")).to_be_disabled()
    _shot(page, "aucun-index")


def test_a_reading_stopped_leaves_the_pasted_text_and_reads_again(page, tmp_path):
    index_of("Dossier Exemple")
    with pymupdf.open(stream=chart("100001", "100002"), filetype="pdf") as one, pymupdf.open() as doc:
        for _ in range(6):
            doc.insert_pdf(one)
        data = doc.tobytes()
    _open(page, tmp_path, data)
    _back(page)
    progress = page.locator("#share-progress")
    expect(progress).to_contain_text("Lecture du document", timeout=20_000)
    progress.get_by_role("button", name="Annuler").click()
    window = page.locator("#back")
    expect(window).to_contain_text("Lecture arrêtée.", timeout=20_000)
    expect(page.locator("#back-error")).to_be_hidden()
    page.locator("#back-pasted").click()
    page.get_by_label("Texte à convertir").fill(ANSWER)
    _found(page, 3)
    page.locator("#back-document").click()
    page.get_by_role("button", name="Lire le document").click()
    expect(progress).to_contain_text("Lecture du document", timeout=20_000)
    progress.get_by_role("button", name="Annuler").click()
    expect(window).to_contain_text("Lecture arrêtée.", timeout=20_000)


def test_the_button_of_structure_and_a_narrow_window(page, tmp_path):
    page.set_viewport_size({"width": 620, "height": 600})
    index_of("Dossier Exemple")
    _open(page, tmp_path, _answer(*[f"Mme Alvane Modèle, compte 10000{k % 2 + 1}, courriel contact1@exemple.invalid" for k in range(20)]))
    page.evaluate("Editor.retour()")
    _found(page, 4)
    window = page.locator("#back")
    _shot(page, "fenetre-etroite")
    box = window.bounding_box()
    assert box["x"] >= 0 and box["x"] + box["width"] <= 620 and box["y"] >= 0 and box["y"] + box["height"] <= 600
    for button in (page.locator("#back-ok"), page.locator("#back-cancel")):
        at = button.bounding_box()
        assert at["x"] >= 0 and at["x"] + at["width"] <= 620 and at["y"] + at["height"] <= 600
    page.locator("#back-cancel").click()
    expect(window).to_be_hidden()
    assert page.locator("button", has_text="Retour à l'original").count() >= 1

"""Step 92, the window « Biffer le document » (recette 92), by Playwright without a real window: the
true server, its child processes and the recognition of the text; Windows is replaced by a list."""

from __future__ import annotations

import os
import re

import pymupdf
import pytest
from playwright.sync_api import expect

from app.engine import index_biffage
from fixtures import e02_pdfs as f, e05_pdfs, e92_pdfs as pdfs
from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401 - autouse: never the real folder
from test_e86_partager import _menu, hands  # noqa: F401 - hands is autouse

SHOTS = os.environ.get("EDITOR_SHOTS")
SECRET = "Mot de passe 92 !"
NAMES = ["Noms", "Comptes et RIB", "Adresses", "Dates de naissance", "Conseillers", "Logos et signatures", "Montants"]
pytestmark = pytest.mark.skipif(e05_pdfs.tessdata_dir() is None, reason="no tessdata")


@pytest.fixture(autouse=True)
def tessdata(monkeypatch):
    monkeypatch.setenv("EDITEUR_PDF_TESSDATA", str(e05_pdfs.tessdata_dir()))


@pytest.fixture(autouse=True)
def nothing_told(page):
    """No value in the console nor in an address, whatever the test does."""
    told = []
    page.on("console", lambda m: told.append(m.text))
    page.on("request", lambda r: told.append(r.url))
    yield
    assert not [t for t in told if re.search("ernolle|14328|Lilas", t, re.I)]


def _open(page, tmp_path, data=None, name="Relevé Vernolle 14328.pdf"):
    path = tmp_path / name
    path.write_bytes(data or pdfs.statement(everywhere=True))
    page.evaluate("p => Editor._openPath(p)", str(path))
    expect(page.locator("#doc-name")).to_have_text(path.name)
    return path


def _biff(page):
    page.locator("#btn-save-menu").click()
    page.locator("#btn-save-biffed").click()
    expect(page.locator("#biff")).to_be_visible(timeout=30_000)


def _row(page, value: str):
    return page.locator("#biff tbody tr").filter(has=page.get_by_text(value, exact=True))


def _shot(page, name):
    if SHOTS:
        page.screenshot(path=os.path.join(SHOTS, name + ".png"))


def _create(page, out):
    page.get_by_role("button", name="Créer la copie biffée").click()
    f.answer_path(page, out)
    expect(page.locator("#biff-done")).to_be_visible(timeout=90_000)


@pytest.mark.parametrize("theme", ["clair", "sombre"])
def test_the_window_of_the_mock_up(page, tmp_path, theme):
    if page.evaluate("document.documentElement.dataset.theme") != theme:
        page.locator("#btn-theme").click()
    _open(page, tmp_path)
    _biff(page)
    window = page.get_by_role("dialog", name="Biffer le document")
    expect(window).to_contain_text("Les vraies valeurs sont remplacées dans une copie. L'original ne change pas.")
    kinds = window.locator(".biff-kind")
    assert kinds.locator("span").all_text_contents() == NAMES
    assert [k.is_checked() for k in kinds.locator("input").all()] == [True] * 6 + [False]
    assert window.locator("thead th").all_text_contents() == ["Remplacer", "Genre", "Vraie valeur", "Remplacée par", "Fois"]
    expect(window).to_contain_text("Relisez les pages avant d'envoyer le fichier\u00a0: aucune détection ne trouve tout.")
    row = _row(page, pdfs.NAME)
    expect(row.locator(".c1")).to_have_text("Nom")
    assert row.locator(".in").input_value() not in ("", pdfs.NAME)
    assert int(row.locator(".c4").text_content()) >= 4
    expect(_row(page, "1 250,75")).to_have_count(0)
    _shot(page, "fenetre-aleatoire-" + theme)
    window.get_by_label("Montants").check()
    expect(_row(page, "1 250,75")).to_have_count(1)
    window.get_by_label("Noms").uncheck()
    expect(row).to_have_count(0)
    page.keyboard.press("Escape")
    expect(page.locator("#biff")).to_be_hidden()
    expect(page.locator("#biff tbody")).to_have_text("")        # nothing stays in the page


def test_the_copy_with_a_new_index_then_the_same_replacements(page, tmp_path):
    path = _open(page, tmp_path)
    before = path.read_bytes()
    _biff(page)
    page.locator("#biff-index").click()
    ask = page.locator("#biff-ask")
    ask.get_by_label("Nom de l'index").fill("Dossier Exemple")
    _shot(page, "nouvel-index")
    ask.get_by_role("button", name="Créer").click()
    expect(ask).to_be_hidden()
    expect(page.locator("#biff-indexes option:checked")).to_have_text("Dossier Exemple")
    _shot(page, "fenetre-index")
    first = _row(page, pdfs.NAME).locator(".in").input_value()
    page.get_by_role("button", name="Créer la copie biffée").click()
    field = page.get_by_label("Chemin du fichier")
    expect(field).to_have_value(re.compile(".pdf$"))
    named = field.input_value()
    assert named.endswith(" biffé.pdf") and "ernolle" not in named and "14328" not in named
    out = tmp_path / "copie.pdf"
    f.answer_path(page, out)
    done = page.locator("#biff-done")
    expect(done).to_be_visible(timeout=90_000)
    expect(done).to_contain_text("l'écriture à la main")
    _shot(page, "copie-creee")
    assert pdfs.left(out.read_bytes()) == [] and path.read_bytes() == before
    done.get_by_role("button", name="Ouvrir la copie").click()
    expect(page.locator("#doc-name")).to_have_text("copie.pdf")

    with pymupdf.open() as doc:
        doc.new_page().insert_text((40, 60), "Courrier de Mme Claire VERNOLLE, compte 14328")
        _open(page, tmp_path, doc.tobytes(), "autre.pdf")
    _biff(page)                                           # its index is found by its values
    expect(page.locator("#biff-indexes option:checked")).to_have_text("Dossier Exemple")
    assert _row(page, pdfs.NAME).locator(".in").input_value() == first


def test_a_row_unticked_a_replacement_typed_and_a_value_added(page, tmp_path):
    _open(page, tmp_path, pdfs.statement())
    _biff(page)
    _row(page, "06 12 34 56 78").get_by_role("checkbox").uncheck()
    _row(page, "claire.vernolle@mail.test").get_by_role("checkbox").uncheck()    # the name goes from it all the same
    name = _row(page, pdfs.NAME).locator(".in")
    name.fill("Cliente ALPHA")
    name.press("Tab")
    error = page.locator("#biff-error")
    account = _row(page, "14328").locator(".in")
    was = account.input_value()
    account.fill("12/03/1961")                            # a real value of the document
    account.press("Enter")
    expect(error).to_contain_text("vraie valeur du document")
    expect(account).to_have_value(was)
    _shot(page, "remplacement-refuse")
    page.get_by_role("button", name="Ajouter une valeur").click()
    value = page.get_by_label("Valeur à remplacer")
    value.fill("Tartempion")
    value.press("Enter")
    expect(error).to_have_text("PurePDF ne trouve pas cette valeur dans les pages.")
    value.fill("Fonds Monde")
    value.press("Enter")
    expect(_row(page, "Fonds Monde").locator(".in")).to_be_focused()
    expect(error).to_be_hidden()
    out = tmp_path / "copie.pdf"
    _create(page, out)
    with pymupdf.open(out) as doc:
        text = "\n".join(p.get_text(sort=True) for p in doc)
    assert "ALPHA" in text and "06 12 34 56 78" in text and "@mail.test" in text
    assert "Fonds Monde" not in text and "Fonds Europe" in text and "14328" in text and "vernolle" not in text.lower()


def test_the_share_gives_the_biffed_copy(page, tmp_path, hands):  # noqa: F811
    _open(page, tmp_path)
    _menu(page)
    page.locator("#share-copy").select_option("biffee")
    expect(page.locator("#share-copy-hint")).to_contain_text("Les données personnelles sont remplacées")
    _shot(page, "partager-biffee")
    page.locator("#share-word").click()
    expect(page.locator("#share-error")).to_contain_text("La copie biffée est un PDF")
    assert hands == []
    page.locator("#share-copier").click()
    expect(page.locator("#biff")).to_be_visible(timeout=60_000)
    page.get_by_role("button", name="Créer et partager").click()
    expect(page.locator("#biff-done")).to_contain_text("presse-papiers", timeout=90_000)
    expect(page.locator("#biff-open")).to_be_hidden()
    [(what, given, kept)] = hands
    assert what == "copy_file" and pdfs.left(kept.read_bytes()) == []
    assert given.name.endswith(" biffé.pdf") and "ernolle" not in given.name and "14328" not in given.name


def test_an_index_with_a_password_renamed_and_erased(page, tmp_path):
    made = index_biffage.create("Dossier fermé", SECRET)
    _open(page, tmp_path, pdfs.statement())
    _biff(page)
    expect(page.locator("#biff-chance")).to_have_attribute("aria-pressed", "true")   # never opened by itself
    page.locator("#biff-index").click()
    ask = page.locator("#biff-ask")
    ask.get_by_label("Mot de passe de l'index", exact=True).fill("un autre mot")
    ask.get_by_role("button", name="Ouvrir").click()
    expect(ask.locator("#biff-ask-error")).to_have_text("Ce n'est pas le mot de passe de cet index.")
    ask.get_by_label("Mot de passe de l'index", exact=True).fill(SECRET)
    ask.get_by_role("button", name="Ouvrir").click()
    expect(page.locator("#biff-index")).to_have_attribute("aria-pressed", "true")
    page.locator("#biff-rename").click()
    ask.get_by_label("Nom de l'index").fill("Dossier Essai")
    ask.get_by_role("button", name="Renommer").click()
    expect(page.locator("#biff-indexes option:checked")).to_have_text("Dossier Essai (mot de passe)")
    page.locator("#biff-delete").click()
    expect(ask).to_contain_text("sera perdue")
    expect(ask.get_by_role("button", name="Annuler")).to_be_focused()
    ask.get_by_role("button", name="Supprimer").click()
    expect(page.locator("#biff-chance")).to_have_attribute("aria-pressed", "true")
    expect(page.locator("#biff-chance")).to_be_focused()
    assert index_biffage.listed() == [] and not (index_biffage.folder() / f"{made.ident}.index").exists()


def test_a_scan_with_nothing_to_read_and_an_empty_list(page, tmp_path):
    with pymupdf.open() as doc:
        sheet = doc.new_page()
        sheet.draw_circle((300, 400), 120, fill=(0.2, 0.5, 0.3))
        _open(page, tmp_path, doc.tobytes(), "dessin.pdf")
    _biff(page)
    expect(page.locator("#biff")).to_contain_text("Aucune valeur trouvée.")
    expect(page.locator("#biff .biff-note")).to_contain_text("Aucun texte lu\u00a0: page 1.")
    expect(page.locator("#biff-ok")).to_be_disabled()


def test_a_reading_stops(page, tmp_path):
    _open(page, tmp_path, pdfs.scanned(pdfs.statement(), dpi=150))
    page.locator("#btn-save-menu").click()
    page.locator("#btn-save-biffed").click()
    progress = page.locator("#share-progress")
    expect(progress).to_contain_text("Lecture du document", timeout=20_000)
    _shot(page, "lecture-en-cours")
    progress.get_by_role("button", name="Annuler").click()
    f.wait_message(page, "info", "Lecture arrêtée")
    expect(page.locator("#biff")).to_be_hidden()


def test_a_narrow_window_keeps_everything_in_reach(page, tmp_path):
    page.set_viewport_size({"width": 700, "height": 640})
    _open(page, tmp_path, pdfs.statement())
    page.evaluate("Editor.biffer()")
    window = page.locator("#biff")
    expect(window).to_be_visible(timeout=60_000)
    _shot(page, "fenetre-etroite")
    box = window.bounding_box()
    assert box["x"] >= 0 and box["x"] + box["width"] <= 700 and box["y"] + box["height"] <= 640
    for name in ("Créer la copie biffée", "Annuler", "Ajouter une valeur"):
        button = window.get_by_role("button", name=name)
        button.scroll_into_view_if_needed()
        at = button.bounding_box()
        assert at["x"] >= 0 and at["x"] + at["width"] <= 700 and at["y"] + at["height"] <= 640, name


def test_what_was_just_typed_counts_before_the_copy(page, tmp_path):
    """« Créer la copie biffée » straight after a replacement or a value: neither is forgotten."""
    _open(page, tmp_path, pdfs.statement())
    _biff(page)
    create = page.get_by_role("button", name="Créer la copie biffée")
    page.get_by_role("button", name="Ajouter une valeur").click()
    page.get_by_label("Valeur à remplacer").fill("Fonds Monde")
    create.click()
    expect(page.locator("#biff-error")).to_contain_text("Valeur ajoutée")
    expect(page.locator("#save-dialog")).to_be_hidden()
    expect(_row(page, "Fonds Monde")).to_have_count(1)
    _row(page, "14328").locator(".in").fill("12/03/1961")      # refused: nothing is made
    create.click()
    expect(page.locator("#biff-error")).to_contain_text("vraie valeur du document")
    expect(page.locator("#save-dialog")).to_be_hidden()
    _row(page, pdfs.NAME).locator(".in").fill("Cliente ALPHA")
    out = tmp_path / "copie.pdf"
    _create(page, out)
    with pymupdf.open(out) as doc:
        text = "\n".join(p.get_text(sort=True) for p in doc)
    assert "ALPHA" in text and "Fonds Monde" not in text and "vernolle" not in text.lower()


def test_a_page_in_doubt_is_told_at_the_end(page, tmp_path):
    """The letters of a name still follow each other in a longer word: the copy is made, and the page is
    named for the user to look at."""
    with pymupdf.open(stream=pdfs.statement(), filetype="pdf") as doc:
        doc[1].insert_text((60, 700), "Code abcvernollexyz", fontsize=10)
        data = doc.tobytes()
    _open(page, tmp_path, data)
    _biff(page)
    _create(page, tmp_path / "copie.pdf")
    expect(page.locator("#biff-done li").filter(has_text="est peut-être encore lisible")).to_contain_text("page 2")
    _shot(page, "copie-doute")


def test_nothing_typed_is_lost_without_a_question(page, tmp_path):
    """Enter on a box ticks it; Escape, the cross and « Annuler » ask before they lose what was typed."""
    asked = []
    keep = {"now": True}

    def questions(n):                                    # the next key goes into a question still open
        for _ in range(100):
            if len(asked) >= n:
                break
            page.wait_for_timeout(50)
        page.evaluate("0")                               # answered only once the question is gone
        assert len(asked) == n

    page.on("dialog", lambda d: (asked.append(d.message), d.dismiss() if keep["now"] else d.accept()))
    _open(page, tmp_path, pdfs.statement())
    _biff(page)
    names = page.locator("#biff-kind-nom")
    expect(names).to_be_focused()
    page.keyboard.press("Enter")
    expect(page.locator("#biff")).to_be_visible()
    expect(names).not_to_be_checked()
    page.keyboard.press("Enter")
    expect(names).to_be_checked()
    _row(page, "14328").locator(".in").fill("777777")
    names.focus()
    page.keyboard.press("Escape")
    questions(1)
    page.keyboard.press("Escape")
    questions(2)
    page.locator("#biff-cancel").click()
    questions(3)
    page.get_by_role("button", name="Fermer", exact=True).click()
    questions(4)
    expect(page.locator("#biff")).to_be_visible()
    assert all("seront perdus" in a for a in asked)
    keep["now"] = False
    page.locator("#biff-cancel").click()
    expect(page.locator("#biff")).to_be_hidden()
    _biff(page)
    page.keyboard.press("Escape")                        # nothing typed: no question
    expect(page.locator("#biff")).to_be_hidden()
    assert len(asked) == 5


def test_what_was_typed_follows_into_a_new_index_and_an_index_keeps_its_own(page, tmp_path):
    _open(page, tmp_path, pdfs.statement())
    _biff(page)
    field = lambda: _row(page, "14328").locator(".in")  # noqa: E731
    field().fill("777777")
    ask = page.locator("#biff-ask")
    page.locator("#biff-index").click()
    ask.get_by_label("Nom de l'index").fill("Dossier A")
    ask.get_by_role("button", name="Créer").click()
    expect(field()).to_have_value("777777")
    _create(page, tmp_path / "copie.pdf")
    page.locator("#biff-done").get_by_role("button", name="Fermer").click()
    _biff(page)
    page.locator("#biff-chance").click()
    # the table is drawn again when the reply comes: what is typed before it would go
    expect(page.locator("#biff-chance")).to_have_attribute("aria-pressed", "true")
    field().fill("888888")
    page.locator("#biff-index").click()
    expect(page.locator("#biff-error")).to_contain_text("il le garde")
    expect(field()).to_have_value("777777")


def test_a_creation_stopped_says_so_and_no_button_lies(page, tmp_path):
    _open(page, tmp_path, pdfs.scanned(pdfs.statement(), dpi=150))
    _biff(page)
    out = tmp_path / "copie.pdf"
    page.get_by_role("button", name="Créer la copie biffée").click()
    f.answer_path(page, out)
    expect(page.locator("#biff-cancel")).to_be_disabled()
    stop = page.locator("#share-progress").get_by_role("button", name="Annuler")
    stop.click(timeout=20_000)
    expect(page.locator("#biff-error")).to_contain_text("Création arrêtée", timeout=30_000)
    expect(page.locator("#biff-ok")).to_be_focused()
    expect(page.locator("#biff-cancel")).to_be_enabled()
    assert not out.exists()


def test_the_end_tells_the_long_replacement_and_the_logo_taken_out(page, tmp_path):
    _open(page, tmp_path, pdfs.statement())
    _biff(page)
    _row(page, "14328").locator(".in").fill("Compte courant de la cliente du dossier numéro un")
    _create(page, tmp_path / "longue.pdf")
    expect(page.locator("#biff-done")).to_contain_text("en très petit\u00a0: page 1")
    page.locator("#biff-done").get_by_role("button", name="Fermer").click()
    _biff(page)
    for kind in ("nom", "compte", "adresse", "naissance", "conseiller"):
        page.locator("#biff-kind-" + kind).uncheck()
    _create(page, tmp_path / "logo.pdf")
    expect(page.locator("#biff-done-text")).to_contain_text("Une image ou une signature retirée.")
    expect(page.locator("#biff-done-text")).not_to_contain_text("0 passage")


def test_a_small_window_shows_the_reason_of_a_refusal(page, tmp_path):
    page.set_viewport_size({"width": 700, "height": 500})
    _open(page, tmp_path, pdfs.statement())
    page.evaluate("Editor.biffer({pages: [0]})")
    expect(page.locator("#biff")).to_be_visible(timeout=30_000)
    expect(page.locator("#biff-sub")).to_contain_text("ne contient que la page 1")
    _row(page, "14328").locator(".in").fill("12/03/1961")
    page.get_by_role("button", name="Créer la copie biffée").click()
    expect(page.locator("#biff-error")).to_contain_text("vraie valeur")
    expect(page.locator("#biff-error")).to_be_in_viewport(ratio=0.95)

"""Step 86, the menu « Partager » of the top bar (recette 86, points 5 to 8), by Playwright without a
real window. Windows is never called: its hand-over is replaced by a list of what it was given."""

from __future__ import annotations

import shutil
from pathlib import Path

import pymupdf
import pytest
from playwright.sync_api import expect

from app import partage_windows
from app.engine import document, partage
from fixtures import e74_pdfs
from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401 - autouse: never the real folder of the preferences

SHARE = "#btn-share"
PANEL = "#share-panel"
SECRET = "Mot de passe 86!"


@pytest.fixture(autouse=True)
def hands(monkeypatch, tmp_path):
    """What Windows is given, the file as it was then; a PC with a mail program, Word and Excel."""
    calls = []
    monkeypatch.setattr(partage, "_base", lambda: str(tmp_path / "PurePDF-partage"))
    monkeypatch.setattr(partage, "_home", None)

    def record(what):
        def call(path, *_title):
            kept = tmp_path / f"donne-{len(calls)}{Path(path).suffix}"
            shutil.copy(path, kept)
            calls.append((what, Path(path), kept))
        return call

    for what in ("share", "mail", "copy_file", "show", "open_file"):
        monkeypatch.setattr(partage_windows, what, record(what))
    for ready in ("share_ready", "mail_ready"):
        monkeypatch.setattr(partage_windows, ready, lambda: True)
    monkeypatch.setattr(partage_windows, "opens", lambda _extension: True)
    yield calls
    if partage._held:
        partage._held.close()


def _pdf(pages=4) -> bytes:
    with pymupdf.open() as doc:
        for n in range(pages):
            doc.new_page().insert_text((60, 90), f"contrat page {n + 1}", fontsize=14)
        return doc.tobytes()


@pytest.fixture
def saved(page, tmp_path):
    path = tmp_path / "Contrat & fils été.pdf"
    path.write_bytes(_pdf())
    page.evaluate("p => Editor._openPath(p)", str(path))
    expect(page.locator("#doc-name")).to_have_text(path.name)
    return path


def _menu(page):
    page.locator(SHARE).click()
    expect(page.locator(PANEL)).to_be_visible()
    page.wait_for_load_state("networkidle")


def _texts(path) -> list[str]:
    with pymupdf.open(path) as doc:
        return [p.get_text().strip() for p in doc]


# ---- point 5: the menu ------------------------------------------------------------------------

def test_the_menu_of_the_mock_up(page, saved):
    _menu(page)
    expect(page.get_by_role("dialog", name=f"Partager « {saved.name} »")).to_be_visible()
    rows = page.locator(PANEL + " .share-act").evaluate_all(
        "(a) => a.map((b) => { const s = b.querySelector('small'); return [b.querySelector('span').firstChild.data, s.hidden ? '' : s.textContent]; })")
    assert rows == [["Avec une application…", "WhatsApp, Outlook, Partage de proximité"],
                    ["Envoyer par mail", "Le PDF est joint au message"], ["Copier le fichier", "À coller où vous voulez"],
                    ["Ouvrir dans Word", ""], ["Tableaux vers Excel", ""], ["Afficher dans le dossier", ""]]
    assert page.locator("#share-pages option").all_text_contents() == ["Tout le document", "Page courante (1)", "Plage de pages"]
    assert page.locator("#share-copy option").all_text_contents() == ["Telle quelle", "Allégée", "Avec mot de passe", "Biffée"]
    box, button = page.locator(PANEL).bounding_box(), page.locator(SHARE).bounding_box()
    assert box["y"] >= button["y"] + button["height"] and box["x"] + box["width"] <= 1280


def test_the_button_waits_for_a_document(page):
    expect(page.locator(SHARE)).to_be_disabled()


@pytest.mark.parametrize("entry, what", [("Avec une application", "share"), ("Envoyer par mail", "mail"),
                                         ("Copier le fichier", "copy_file")])
def test_a_choice_hands_a_copy_of_the_document_to_windows(page, saved, hands, entry, what):
    before = saved.read_bytes()
    page.evaluate("Editor.api('/api/pages/rotate', {json: {pages: [0], delta: 90}}).then(() => Editor.refresh())")
    expect(page.locator("#doc-modified")).to_be_visible()
    _menu(page)
    page.locator(PANEL).get_by_role("button", name=entry).click()
    expect(page.locator(PANEL)).to_be_hidden()
    page.wait_for_function("document.activeElement.id === 'btn-share'")
    for _ in range(100):
        if hands:
            break
        page.wait_for_timeout(50)
    (called, path, kept), = hands
    assert called == what and path != saved and path.name == saved.name
    with pymupdf.open(kept) as doc:              # the changes in progress are in the copy
        assert doc[0].rotation == 90 and doc.page_count == 4
    assert saved.read_bytes() == before          # and the file did not change
    expect(page.locator("#doc-modified")).to_be_visible()
    expect(page.locator("#messages .message.error")).to_have_count(0)


def test_excel_opens_the_tables(page, ui, hands):
    ui.open_bytes(page, "stock.pdf", e74_pdfs.long_table())
    ui.wait_open(page, "stock.pdf", 3)
    _menu(page)
    page.locator("#share-excel").click()
    expect(page.locator("#messages .message.success").last).to_have_text(
        "« stock.xlsx » s'ouvre avec 1 tableau. Pour le garder, enregistrez-le dans un de vos dossiers.", timeout=30000)
    (called, path, _), = hands
    assert called == "open_file" and path.suffix == ".xlsx"


def test_a_document_without_a_table_says_it(page, saved, hands):
    _menu(page)
    page.locator("#share-excel").click()
    expect(page.locator("#messages .message.error").last).to_have_text("Aucun tableau trouvé dans ces pages.")
    assert hands == []


def test_word_gets_the_page_chosen(page, saved, hands):
    _menu(page)
    page.locator("#share-pages").select_option("current")
    page.locator("#share-word").click()
    expect(page.locator("#messages .message.success").last).to_contain_text(".docx » s'ouvre.", timeout=30000)
    (called, path, _), = hands
    assert called == "open_file" and path.suffix == ".docx"


def test_the_folder_shows_the_document_itself_when_it_has_no_change(page, saved, hands):
    _menu(page)
    page.locator("#share-dossier").click()
    page.wait_for_function("document.activeElement.id === 'btn-share'")
    for _ in range(100):
        if hands:
            break
        page.wait_for_timeout(50)
    assert [(c, p) for c, p, _ in hands] == [("show", saved)]


# ---- point 6: the pages and the copy -----------------------------------------------------------

def test_a_range_and_a_password_shape_the_file(page, saved, hands):
    asked = []
    page.on("request", lambda r: asked.append(r.url))
    said = []
    page.on("console", lambda m: said.append(m.text))
    _menu(page)
    page.locator("#share-pages").select_option("range")
    expect(page.locator("#share-range")).to_be_focused()
    page.locator("#share-range").fill("2-3")
    page.locator("#share-copy").select_option("protegee")
    expect(page.locator("#share-password")).to_be_focused()
    expect(page.locator("#share-word small")).to_have_text("Sans mot de passe")
    page.keyboard.type(SECRET)
    page.locator("#share-copier").click()
    expect(page.locator("#share-error")).to_have_text("Les deux saisies du mot de passe diffèrent.")
    expect(page.locator("#share-confirmation")).to_be_focused()
    page.keyboard.type(SECRET)
    page.locator("#share-copier").click()
    expect(page.locator("#messages .message.success").last).to_contain_text("est copié")
    (_, path, kept), = hands
    with pymupdf.open(kept) as doc:
        assert doc.needs_pass and doc.authenticate(SECRET)
        assert [p.get_text().strip() for p in doc] == ["contrat page 2", "contrat page 3"]
    # the password is nowhere: no address, no message, no journal of the page, no field
    assert not [u for u in asked if "passe" in u or "86!" in u]
    assert SECRET not in page.locator("#messages").text_content() and not [t for t in said if SECRET in t]
    assert page.locator("#share-password").input_value() == "" == page.locator("#share-confirmation").input_value()
    assert document.info()["page_count"] == 4


def test_a_password_refused_and_a_range_refused_are_said_at_their_field(page, saved, hands):
    _menu(page)
    page.locator("#share-copy").select_option("protegee")
    page.locator("#share-password").fill("été")
    page.locator("#share-mail").click()
    expect(page.locator("#share-error")).to_contain_text("lettres sans accent")
    expect(page.locator("#share-password")).to_be_focused()
    page.locator("#share-copy").select_option("telle")
    page.locator("#share-pages").select_option("range")
    page.locator("#share-range").fill("9")
    page.locator("#share-mail").click()
    expect(page.locator("#share-error")).to_be_visible()
    expect(page.locator("#share-range")).to_be_focused()
    assert hands == [] and page.locator(PANEL).is_visible()


def test_a_light_copy_says_what_it_weighs(page, saved, hands):
    _menu(page)
    page.locator("#share-copy").select_option("allegee")
    expect(page.locator("#share-copy-hint")).to_have_text("Les images sont réduites pour que le fichier pèse moins.")
    page.locator("#share-copier").click()
    expect(page.locator("#messages .message.success").last).to_contain_text("al", timeout=15000)
    assert hands[0][0] == "copy_file"


def test_the_pages_chosen_in_the_thumbnails_are_proposed(page, saved, hands):
    page.locator('.thumb[data-page="1"]').click()
    page.locator('.thumb[data-page="3"]').click(modifiers=["Control"])
    _menu(page)
    option = page.locator('#share-pages option[value="selection"]')
    expect(option).to_have_text("Pages choisies (2, 4)")
    page.locator("#share-pages").select_option("selection")
    page.locator("#share-copier").click()
    expect(page.locator("#messages .message.success").last).to_contain_text("est copié")
    assert _texts(hands[0][2]) == ["contrat page 2", "contrat page 4"]


# ---- point 8: what this PC cannot do -----------------------------------------------------------

@pytest.mark.parametrize("ready, entry, sub, title", [
    ("mail_ready", "mail", "Aucune messagerie ne peut joindre un fichier", "Aucune messagerie ne peut joindre le fichier"),
    ("share_ready", "application", "Le partage de Windows n'est pas disponible", "Le partage de Windows n'est pas disponible"),
    ("opens", "word", "Aucun logiciel n'ouvre les fichiers Word", "Word n'est pas installé"),
    ("opens", "excel", "Aucun logiciel n'ouvre les fichiers Excel", "Excel n'est pas installé")])
def test_what_this_pc_cannot_do_is_said_and_the_copy_is_proposed(page, saved, hands, monkeypatch, ready, entry, sub, title):
    monkeypatch.setattr(partage_windows, ready, lambda *_a: False)
    _menu(page)
    row = page.locator(f"#share-{entry}")
    expect(row.locator("small")).to_have_text(sub)
    row.click()
    box = page.get_by_role("dialog", name=title)
    expect(box).to_be_visible()
    box.get_by_role("button", name="Fermer").click()
    expect(box).to_be_hidden()
    assert hands == []
    expect(page.locator(SHARE)).to_be_focused()
    _menu(page)
    row.click()
    expect(box.get_by_role("button", name="Copier le fichier")).to_be_focused()
    page.keyboard.press("Enter")
    expect(page.locator("#messages .message.success").last).to_contain_text("est copié")
    assert [c for c, _, _ in hands] == ["copy_file"]


def test_the_copy_made_instead_of_word_keeps_the_password_asked_for(page, saved, hands, monkeypatch):
    monkeypatch.setattr(partage_windows, "opens", lambda _extension: False)
    _menu(page)
    page.locator("#share-copy").select_option("protegee")
    page.locator("#share-word").click()
    expect(page.locator("#share-error")).to_be_visible()     # no password yet
    page.locator("#share-password").fill(SECRET)
    page.locator("#share-confirmation").fill(SECRET)
    page.locator("#share-word").click()
    page.locator("#share-refusal").get_by_role("button", name="Copier le fichier").click()
    expect(page.locator("#messages .message.success").last).to_contain_text("est copié")
    (_, _, kept), = hands
    with pymupdf.open(kept) as doc:
        assert doc.needs_pass


def test_a_refusal_of_windows_proposes_the_copy(page, saved, hands, monkeypatch):
    def refused(*_a):
        raise partage_windows.HandError("refused")

    monkeypatch.setattr(partage_windows, "mail", refused)
    _menu(page)
    page.locator("#share-mail").click()
    box = page.locator("#share-refusal")
    expect(box).to_be_visible()
    page.keyboard.press("Escape")
    expect(box).to_be_hidden()
    assert hands == []


# ---- the keyboard, the narrow window, the time -------------------------------------------------

def test_the_keyboard_does_everything(page, saved, hands):
    page.locator(SHARE).focus()
    page.keyboard.press("Enter")
    expect(page.locator("#share-application")).to_be_focused()
    page.keyboard.press("ArrowUp")
    expect(page.locator("#share-dossier")).to_be_focused()
    page.keyboard.press("Home")
    page.keyboard.press("ArrowDown")
    page.keyboard.press("ArrowDown")
    expect(page.locator("#share-copier")).to_be_focused()
    page.keyboard.press("Escape")
    expect(page.locator(PANEL)).to_be_hidden()
    expect(page.locator(SHARE)).to_be_focused()
    page.keyboard.press("ArrowDown")
    page.keyboard.press("End")
    page.keyboard.press("Tab")
    expect(page.locator("#share-pages")).to_be_focused()
    page.keyboard.press("Tab")
    page.keyboard.press("Tab")
    expect(page.locator(PANEL)).to_be_hidden()
    expect(page.locator(SHARE)).to_be_focused()
    page.keyboard.press("Space")
    page.keyboard.press("ArrowDown")
    page.keyboard.press("ArrowDown")
    page.keyboard.press("Enter")
    expect(page.locator("#messages .message.success").last).to_contain_text("est copié")


@pytest.mark.parametrize("size", [(560, 480), (760, 720)])
def test_a_small_window_holds_the_whole_menu(page, saved, size):
    page.set_viewport_size({"width": size[0], "height": size[1]})
    page.get_by_role("button", name="Partager").click()
    page.locator("#share-pages").select_option("range")
    page.locator("#share-copy").select_option("protegee")
    box = page.locator(PANEL).bounding_box()
    assert box["x"] >= 0 and box["x"] + box["width"] <= size[0] and box["y"] + box["height"] <= size[1], box
    page.locator("#share-confirmation").scroll_into_view_if_needed()
    expect(page.locator("#share-confirmation")).to_be_in_viewport()


def test_a_click_elsewhere_and_the_end_of_the_document_close_the_menu(page, saved):
    _menu(page)
    page.locator("#viewer").click(position={"x": 60, "y": 400})
    expect(page.locator(PANEL)).to_be_hidden()
    _menu(page)
    page.locator(SHARE).click()
    expect(page.locator(PANEL)).to_be_hidden()


def test_a_long_copy_shows_its_progress_and_stops(page, saved, hands, monkeypatch):
    stopped = []
    real = partage.prepare

    def slow(*args, **kwargs):
        import time
        for _ in range(100):
            if stopped:
                raise document.DocumentError("share_cancelled", "stopped", status=409)
            time.sleep(0.1)
        return real(*args, **kwargs)

    monkeypatch.setattr(partage, "prepare", slow)
    monkeypatch.setattr(partage, "cancel", lambda: stopped.append(1) or {"cancelled": True})
    _menu(page)
    page.locator("#share-copier").click()
    box = page.get_by_role("dialog", name="Préparation du fichier")
    expect(box).to_be_visible()
    box.get_by_role("button", name="Annuler").click()
    expect(box).to_be_hidden(timeout=10000)
    expect(page.locator("#messages .message").last).to_have_text("Partage annulé.")
    assert hands == []


def test_a_text_being_typed_goes_in_the_copy(page, saved, ui, hands):
    ui.command(page, "Texte").click()
    box = page.locator("#page-image").bounding_box()
    page.mouse.click(box["x"] + box["width"] * 0.4, box["y"] + box["height"] * 0.5)
    expect(page.get_by_label("Texte à ajouter")).to_be_focused()
    page.keyboard.type("ajout du jour")
    _menu(page)
    page.locator("#share-copier").click()
    page.get_by_role("dialog").get_by_role("button", name="Oui", exact=True).click()
    expect(page.locator("#messages .message.success").last).to_contain_text("est copié")
    assert "ajout du jour" in _texts(hands[0][2])[0]

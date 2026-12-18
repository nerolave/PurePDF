"""Step 51, points 4 to 8: « Chercher et masquer » in the panel Structure, through the page."""

from __future__ import annotations

from urllib.parse import urlparse

from playwright.sync_api import expect

from app.engine import document
from fixtures import e51_pdfs as F
from test_e51_zone_a_masquer import answer_dialogs, open_doc, panel, redacts, wait_marks

KINDS = ["IBAN", "Numéro de sécurité sociale", "Adresse de courriel", "Numéro de téléphone"]


def open_find(page, ui):
    open_doc(page, ui, "motifs.pdf", F.patterns())
    panel(page).get_by_role("button", name="Chercher et masquer").click()
    view = page.locator(".cav-find")
    expect(view).to_be_visible()
    return view


def test_the_patterns_each_with_its_box_and_a_free_field(page, ui):
    view = open_find(page, ui)
    for name in KINDS:
        expect(view.get_by_role("checkbox", name=name, exact=True)).to_be_checked()
    expect(view.get_by_role("textbox", name="Mot ou expression")).to_be_visible()
    expect(page.get_by_role("button", name="Marquer la sélection")).to_be_disabled()


def test_search_lists_page_by_page_and_says_the_pages_not_read(page, ui):
    view = open_find(page, ui)
    paths, bodies = [], []

    def seen(request):
        paths.append(request.url)
        if urlparse(request.url).path == "/api/structure/find":
            bodies.append(request.method)

    page.on("request", seen)
    view.get_by_role("textbox", name="Mot ou expression").fill("dossier rouge")
    view.get_by_role("button", name="Chercher").click()
    results = view.locator(".cav-results")
    expect(results.locator(".cav-summary")).to_have_text("9 occurrences trouvées sur 2 pages.")
    expect(results.locator(".cav-unread")).to_contain_text("1 page sans texte n'a pas été lue (page 2)")
    assert results.locator("h4").all_inner_texts() == ["Page 1", "Page 3"]
    matches = results.locator("mark").all_inner_texts()
    assert F.iban() in matches and F.nir() in matches and F.MAIL in matches and F.PHONE in matches
    assert F.iban(*F.SPLIT_IBAN) in matches and F.nir(F.CORSICA) in matches
    assert "Dossier Rouge" in matches and "dossier rouge" in matches
    assert F.bad_iban() not in matches and F.bad_nir() not in matches
    boxes = results.get_by_role("checkbox")
    assert boxes.count() == 9 and all(boxes.nth(i).is_checked() for i in range(9))
    # the values went in the body of a POST, never in an address
    assert bodies == ["POST"]
    for url in paths:
        for value in ("dossier", F.MAIL, F.iban().replace(" ", "")):
            assert value not in url, url
    # nothing is applied, nothing is posed by the search
    assert redacts() == [[], [], []]


def test_mark_the_selection_poses_marks_and_applies_nothing(page, ui, tmp_path):
    view = open_find(page, ui)
    for name in ("Numéro de sécurité sociale", "Adresse de courriel", "Numéro de téléphone"):
        view.get_by_role("checkbox", name=name, exact=True).uncheck()
    view.get_by_role("button", name="Chercher").click()
    results = view.locator(".cav-results")
    expect(results.locator(".cav-summary")).to_have_text("2 occurrences trouvées sur 2 pages.")
    # the user unticks the IBAN of page 3
    results.get_by_role("checkbox").nth(1).uncheck()
    page.get_by_role("button", name="Marquer la sélection").click()
    expect(page.locator(".message.success").last).to_contain_text("1 zone à masquer posée")
    wait_marks(page, 1)
    assert [len(r) for r in redacts()] == [1, 0, 0]
    assert page.evaluate("Editor.state.doc.undo_label") == "Marquage de la sélection"
    with document.locked() as doc:
        assert F.iban().split()[1] in doc[0].get_text()  # nothing applied
    # back in Structure, the mark waits for « Appliquer »
    expect(panel(page).locator("li[data-page='0']")).to_contain_text("1 zone")
    answer_dialogs(page)
    panel(page).get_by_role("button", name="Tout appliquer").click()
    expect(panel(page)).to_contain_text("Aucun caviardage en attente.")
    with document.locked() as doc:
        text = doc[0].get_text()
        assert F.iban() not in text and F.bad_iban() in text  # the wrong key was not proposed
        assert F.MAIL in text and "Mauvais IBAN" in text


def test_nothing_asked_says_so(page, ui):
    view = open_find(page, ui)
    for name in KINDS:
        view.get_by_role("checkbox", name=name, exact=True).uncheck()
    view.get_by_role("button", name="Chercher").click()
    expect(page.locator(".message.error").last).to_have_text("Cochez un motif ou saisissez un mot à chercher.")

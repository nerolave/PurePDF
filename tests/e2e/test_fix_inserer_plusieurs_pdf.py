"""« Insérer un PDF » takes several files in one gesture (ergonomics review of the owner).

The files chosen are inserted in the order chosen, where a single file goes, as one operation
(one step of « Annuler »). A source refused (not a PDF, cut short, protected and its password
not given) is named and nothing is inserted, the files accepted included.
"""

from __future__ import annotations

from playwright.sync_api import expect

from fixtures import e02_pdfs as f

PDF = "application/pdf"


def _intact(page) -> None:
    state = f.doc_state(page)
    assert state["page_count"] == 5 and not state["modified"] and not state["can_undo"], state


def test_the_chooser_of_inserer_takes_several_files(page):
    f.open_doc(page, f.words_pdf())
    with page.expect_file_chooser() as chooser:
        page.get_by_role("button", name="Insérer un PDF", exact=True).click()
    assert chooser.value.is_multiple()


def test_several_files_go_in_the_order_chosen_as_one_operation(page, tmp_path):
    f.open_doc(page, f.words_pdf())
    f.thumb(page, 2).click()
    f.pick(page, "Insérer un PDF", [("o.pdf", f.other_pdf(), PDF), ("s.pdf", f.source_pdf(), PDF)])
    f.wait_message(page, "success", "3 pages insérées après la page 2 (2 fichiers).")
    f.wait_message(page, "info", "Les signets des PDF insérés ne sont pas repris.")
    expect(page.locator(".thumb")).to_have_count(8)
    assert page.evaluate("Editor.state.page") == 2
    out = tmp_path / "inserted.pdf"
    f.save_as(page, out)
    assert f.read_back(out)[0] == ["ambre", "bleu", "zinc", "xenon", "yucca", "cuivre", "dune", "ebene"]
    page.locator("body").press("Control+z")  # one step takes every file back
    expect(page.locator(".thumb")).to_have_count(5)
    assert not f.doc_state(page)["can_undo"]
    page.locator("body").press("Control+y")
    expect(page.locator(".thumb")).to_have_count(8)


def test_one_file_alone_keeps_its_messages(page):
    f.open_doc(page, f.words_pdf())
    f.pick(page, "Insérer un PDF", [("s.pdf", f.source_pdf(), PDF)])
    f.wait_message(page, "success", "2 pages insérées après la page 1.")
    f.wait_message(page, "info", "Les signets du PDF inséré ne sont pas repris.")


def test_one_source_refused_is_named_and_nothing_is_inserted(page):
    f.open_doc(page, f.words_pdf())
    f.pick(page, "Insérer un PDF", [("s.pdf", f.source_pdf(), PDF), ("notes.pdf", f.NOT_PDF, PDF)])
    f.wait_message(page, "error", "« notes.pdf » n'est pas un PDF lisible.")
    _intact(page)
    cut = f.source_pdf()
    f.pick(page, "Insérer un PDF", [("s.pdf", cut, PDF), ("coupe.pdf", cut[:len(cut) // 2], PDF)])
    expect(page.locator(".message.error").filter(has_text="« coupe.pdf »").last).to_be_visible()
    _intact(page)
    expect(page.locator(".thumb")).to_have_count(5)


def test_a_protected_source_among_several_asks_its_password(page):
    f.open_doc(page, f.words_pdf())
    files = [("o.pdf", f.other_pdf(), PDF), ("secret.pdf", f.encrypted_source_pdf(), PDF)]
    f.pick(page, "Insérer un PDF", files)
    dialog = page.get_by_role("dialog", name="PDF protégé")
    expect(dialog).to_contain_text("« secret.pdf » est protégé")
    dialog.get_by_role("button", name="Fermer", exact=True).last.click()
    f.wait_message(page, "info", "Opération annulée.")
    _intact(page)
    f.pick(page, "Insérer un PDF", files)
    page.get_by_label("Mot de passe du PDF").fill(f.PASSWORD)
    page.get_by_role("button", name="Valider le mot de passe").click()
    f.wait_message(page, "success", "3 pages insérées après la page 1 (2 fichiers).")
    assert f.doc_state(page)["page_count"] == 8

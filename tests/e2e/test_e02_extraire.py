"""Step 02, point 5 in the page: extract the selection to a new PDF file.

Since step 08 (point 9) the extract is "Sauvegarder dans un nouveau PDF" in the menu of a
thumbnail; every check of the file written is kept.
"""

from __future__ import annotations

from playwright.sync_api import expect

from fixtures import e02_pdfs as f


def _save_to_new_pdf(page):
    """Step 08: the extract is "Sauvegarder dans un nouveau PDF" of the menu of a selected thumbnail."""
    first = page.evaluate("Math.min(...Editor.state.selection)")
    f.thumb(page, first + 1).click(button="right")
    page.get_by_role("menuitem", name="Enregistrer dans un nouveau PDF", exact=True).click()


def test_extract_selection_in_document_order(page, tmp_path):
    f.open_doc(page, f.words_pdf())
    f.thumb(page, 4).click()
    f.thumb(page, 2).click(modifiers=["Control"])
    _save_to_new_pdf(page)
    expect(page.get_by_label("Chemin du fichier")).to_have_value("doc_extrait.pdf")
    out = tmp_path / "part.pdf"
    f.answer_path(page, out)
    f.wait_message(page, "success", "2 pages enregistrées dans " + str(out))
    assert f.read_back(out)[0] == ["bleu", "dune"]
    state = f.doc_state(page)
    assert state["page_count"] == 5 and not state["modified"] and not state["can_undo"]
    expect(page.locator("#doc-modified")).to_be_hidden()
    assert not [p for p in tmp_path.iterdir() if p.suffix == ".tmp"]


def test_existing_file_replaced_only_after_confirmation(page, tmp_path):
    f.open_doc(page, f.words_pdf())
    out = tmp_path / "exists.pdf"
    out.write_bytes(b"old")
    page.once("dialog", lambda d: d.dismiss())
    _save_to_new_pdf(page)
    f.answer_path(page, out)
    f.wait_message(page, "info", "Opération annulée")
    assert out.read_bytes() == b"old"
    messages = []
    page.once("dialog", lambda d: (messages.append(d.message), d.accept()))
    _save_to_new_pdf(page)
    f.answer_path(page, out)
    f.wait_message(page, "success", "1 page enregistrée")
    assert "existe déjà" in messages[0]
    assert f.read_back(out)[0] == ["ambre"]


def test_bad_targets_refused_with_a_message(page, tmp_path):
    src = tmp_path / "doc.pdf"
    src.write_bytes(f.words_pdf())
    page.evaluate("(p) => Editor._openPath(p)", str(src))
    expect(page.locator("#doc-name")).to_have_text("doc.pdf")
    for path, text in [(tmp_path / "sans_extension", "doit se terminer par .pdf"),
                       (tmp_path, "désigne un dossier"),
                       (tmp_path / "absent" / "x.pdf", "dossier de destination n'existe pas"),
                       (src, "celui du document ouvert")]:
        _save_to_new_pdf(page)
        f.answer_path(page, path)
        f.wait_message(page, "error", text)
    assert sorted(p.name for p in tmp_path.iterdir()) == ["doc.pdf"]


def test_native_window_paths_insert_and_extract(page, tmp_path):
    """In the window, pickFile and pickSavePath give paths (stand-in of the pywebview bridge)."""
    source = tmp_path / "source.pdf"
    source.write_bytes(f.source_pdf())
    out = tmp_path / "native.pdf"
    out.write_bytes(b"old")
    page.evaluate("""([src, out]) => { window.pywebview = { api: {
        pick_files: async () => src, pick_save_path: async () => out } }; Editor.native = true; }""",
                  [str(source), str(out)])
    page.evaluate("(p) => Editor._openPath(p)", str(source))
    expect(page.locator("#doc-name")).to_have_text("source.pdf")
    page.get_by_role("button", name="Insérer un PDF", exact=True).click()
    f.wait_message(page, "success", "2 pages insérées après la page 1")
    _save_to_new_pdf(page)
    # the native dialog of Windows confirmed the overwrite itself
    f.wait_message(page, "success", "1 page enregistrée")
    assert f.read_back(out)[0] == ["xenon"]

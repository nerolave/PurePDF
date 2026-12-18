"""Step 02, points 4, 9 and 10 in the page: insert a PDF, merge PDF files.

Since step 08 (point 9) "Fusionner" is no longer in the toolbar: the merge tests call its
route from the page, with the same checks of the document and of the file written.
"""

from __future__ import annotations

from playwright.sync_api import expect

from fixtures import e02_pdfs as f


def _merge_by_api(page, files):
    """Step 08 (point 9): "Fusionner" left the toolbar, its route stays; the page calls it.

    ``files`` (name, bytes) are sent as the page sent them (multipart, one ``passwords``
    entry per file). Returns {"info": ...} or {"code": ..., "data": ...}; the page is refreshed.
    """
    import base64

    return page.evaluate("""async (files) => {
        const form = new FormData();
        for (const [name, b64] of files) {
            const bytes = Uint8Array.from(atob(b64), (c) => c.charCodeAt(0));
            form.append("files", new File([bytes], name, {type: "application/pdf"}), name);
        }
        form.append("options", JSON.stringify({passwords: files.map(() => null)}));
        let out;
        try { out = {info: await Editor.api("/api/pages/merge", {form, quiet: true})}; }
        catch (e) { out = {code: e.code, data: e.data}; }
        await Editor.refresh();
        return out;
    }""", [[n, base64.b64encode(b).decode()] for n, b in files])

PDF = "application/pdf"


def test_insert_after_the_displayed_page(page, tmp_path):
    f.open_doc(page, f.words_pdf())
    f.thumb(page, 2).click()
    f.pick(page, "Insérer un PDF", [("source.pdf", f.source_pdf(), PDF)])
    f.wait_message(page, "success", "2 pages insérées après la page 2")
    f.wait_message(page, "info", "Les signets du PDF inséré ne sont pas repris")
    expect(page.locator(".thumb")).to_have_count(7)
    assert page.evaluate("Editor.state.page") == 2
    out = tmp_path / "inserted.pdf"
    f.save_as(page, out)
    assert f.read_back(out)[0] == ["ambre", "bleu", "xenon", "yucca", "cuivre", "dune", "ebene"]
    page.locator("body").press("Control+z")
    expect(page.locator(".thumb")).to_have_count(5)
    page.locator("body").press("Control+y")
    expect(page.locator(".thumb")).to_have_count(7)


def test_merge_several_files_in_the_order_given(page, tmp_path):
    f.open_doc(page, f.words_pdf(f.WORDS[:2]))
    out = _merge_by_api(page, [("o.pdf", f.other_pdf()), ("s.pdf", f.source_pdf())])
    assert out["info"]["added"] == 3, out
    expect(page.locator(".thumb")).to_have_count(5)
    out = tmp_path / "merged.pdf"
    f.save_as(page, out)
    assert f.read_back(out)[0] == ["ambre", "bleu", "zinc", "xenon", "yucca"]
    page.get_by_role("button", name="Annuler", exact=True).click()
    expect(page.locator(".thumb")).to_have_count(2)


def test_encrypted_source_asks_its_password_wrong_one_changes_nothing(page):
    f.open_doc(page, f.words_pdf())
    f.pick(page, "Insérer un PDF", [("secret.pdf", f.encrypted_source_pdf(), PDF)])
    dialog = page.get_by_role("dialog", name="PDF protégé")
    expect(dialog).to_be_visible()
    expect(dialog).to_contain_text("« secret.pdf » est protégé")
    page.get_by_label("Mot de passe du PDF").fill("faux")
    page.get_by_role("button", name="Valider le mot de passe").click()
    f.wait_message(page, "warning", "Mot de passe incorrect pour « secret.pdf »")
    expect(dialog).to_contain_text("Mot de passe incorrect, réessayez.")
    assert f.doc_state(page)["page_count"] == 5 and not f.doc_state(page)["can_undo"]
    page.get_by_label("Mot de passe du PDF").fill(f.PASSWORD)
    page.get_by_role("button", name="Valider le mot de passe").click()
    f.wait_message(page, "success", "2 pages insérées")
    assert f.doc_state(page)["page_count"] == 7


def test_password_dialog_closed_changes_nothing(page):
    f.open_doc(page, f.words_pdf())
    out = _merge_by_api(page, [("secret.pdf", f.encrypted_source_pdf())])
    assert out["code"] == "password_required" and out["data"]["source"] == 0, out
    assert f.doc_state(page)["page_count"] == 5 and not f.doc_state(page)["modified"]


def test_not_a_pdf_is_refused_document_intact(page):
    f.open_doc(page, f.words_pdf())
    f.pick(page, "Insérer un PDF", [("notes.pdf", f.NOT_PDF, PDF)])
    f.wait_message(page, "error", "« notes.pdf » n'est pas un PDF lisible.")
    out = _merge_by_api(page, [("ok.pdf", f.other_pdf()), ("image.pdf", f.png_image())])
    assert out["code"] == "not_pdf" and out["data"]["name"] == "image.pdf", out
    state = f.doc_state(page)
    assert state["page_count"] == 5 and not state["modified"]

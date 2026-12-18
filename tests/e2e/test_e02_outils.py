"""Step 02, points 9, 10 and 14 in the page: the tools, their state, a series of operations saved.

Since step 08 (point 9) "Extraire" and "Fusionner" are not in the toolbar; the merge of the
series goes through its route, called from the page.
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

PAGES = ["Tourner à gauche", "Tourner à droite", "Supprimer", "Insérer un PDF", "Présentation"]
CONVERT = ["Images vers PDF", "PDF vers images", "PDF vers Word", "Exporter", "Données du formulaire"]


def test_tools_in_their_groups_inactive_without_document(page, ui):
    # Since step 09 a group's commands live in the panel of its task of the rail, each
    # command named by its label (aria-label; its text also carries its sentence).
    groups = page.evaluate("""() => Object.fromEntries([['Pages', 'pages'], ['Convertir', 'convertir']]
        .map(([g, task]) => [g, Array.from(document.querySelectorAll(
            '#extra-tools .task-cmds[data-task="' + task + '"] .cmd')).map(b => b.getAttribute('aria-label'))]))""")
    assert groups == {"Pages": PAGES, "Convertir": CONVERT}
    for label in PAGES + CONVERT[1:]:
        expect(ui.command(page, label)).to_be_disabled()
    expect(ui.command(page, "Images vers PDF")).to_be_enabled()
    expect(page.get_by_label("Tourner toutes les pages")).to_be_disabled()
    f.open_doc(page, f.words_pdf())
    for label in PAGES + CONVERT:
        expect(ui.command(page, label)).to_be_enabled()
    expect(page.get_by_label("Tourner toutes les pages")).to_be_enabled()


def test_series_of_operations_saved_then_undone(page, tmp_path):
    f.open_doc(page, f.words_pdf())
    f.thumb(page, 1).click()
    page.get_by_role("button", name="Tourner à droite", exact=True).click()
    f.wait_message(page, "success", "Rotation à droite de 1 page")
    f.thumb(page, 2).click()
    page.get_by_role("button", name="Supprimer", exact=True).click()
    f.wait_message(page, "success", "1 page supprimée")
    assert _merge_by_api(page, [("o.pdf", f.other_pdf())])["info"]["added"] == 1
    expect(page.locator(".thumb")).to_have_count(5)
    box = f.thumb(page, 1).bounding_box()
    with page.expect_response("**/api/pages/move"):
        f.thumb(page, 5).drag_to(f.thumb(page, 1), target_position={"x": box["width"] / 2, "y": 4})
    f.wait_message(page, "success", "déplacée en position 1")
    out = tmp_path / "series.pdf"
    f.save_as(page, out)
    assert f.read_back(out) == (["zinc", "ambre", "cuivre", "dune", "ebene"], [0, 90, 0, 0, 0])
    for label, count in [("Déplacement des pages", 5), ("Fusion de PDF", 4),
                         ("Suppression des pages", 5), ("Rotation des pages", 5)]:
        page.locator("body").press("Control+z")
        page.wait_for_function("(l) => Editor.state.doc.redo_label === l", arg=label)
        expect(page.locator(".thumb")).to_have_count(count)
    state = f.doc_state(page)
    assert not state["can_undo"] and [p["rotation"] for p in state["pages"]] == [0] * 5

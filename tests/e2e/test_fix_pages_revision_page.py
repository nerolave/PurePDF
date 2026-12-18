"""Review of the engine, finding 12, from the page: the page tools send the revision they show.

Defect: rotate, delete, move and insert named pages by their numbers only. A gesture made on a
view the document had left acted on the pages that took those numbers since.

Expected: each request carries ``Editor.state.doc.revision``; on a view left behind the gesture
is refused with a French message, nothing changes, and the page shows the document of now.
"""

from __future__ import annotations

import json

from playwright.sync_api import expect

from fixtures import e02_pdfs as f

PDF = "application/pdf"
STALE = "Le document a changé entre-temps"


def _changed_behind_the_page(page) -> None:
    """Another change the page did not read: its first page deleted, no refresh."""
    page.evaluate("Editor.api('/api/pages/delete', {json: {pages: [0]}})")


def test_every_page_request_carries_the_revision_shown(page):
    f.open_doc(page, f.words_pdf())
    sent = []
    page.on("request", lambda r: sent.append((r.url.split("/api/pages/")[-1], r.post_data))
            if "/api/pages/" in r.url else None)
    # the body of a multipart request is not given to the test: its field « options » is read
    # where the page hands it to Editor.api
    page.evaluate("""() => {
      window.sentOptions = [];
      const api = Editor.api;
      Editor.api = (path, opts) => {
        if (opts && opts.form) window.sentOptions.push(opts.form.get("options"));
        return api(path, opts);
      };
    }""")

    def last(name):
        assert sent and sent[-1][0] == name, sent
        return sent[-1][1]

    shown = page.evaluate("Editor.state.doc.revision")
    f.thumb(page, 2).click()
    page.get_by_role("button", name="Tourner à droite", exact=True).click()
    f.wait_message(page, "success", "Rotation à droite de 1 page")
    assert json.loads(last("rotate"))["revision"] == shown

    shown = page.evaluate("Editor.state.doc.revision")
    f.pick(page, "Insérer un PDF", [("source.pdf", f.source_pdf(), PDF)])
    f.wait_message(page, "success", "2 pages insérées après la page 2")
    last("insert")
    assert json.loads(page.evaluate("window.sentOptions")[-1])["revision"] == shown

    shown = page.evaluate("Editor.state.doc.revision")
    f.thumb(page, 1).click()
    page.get_by_role("button", name="Supprimer", exact=True).click()
    f.wait_message(page, "success", "1 page supprimée")
    assert json.loads(last("delete"))["revision"] == shown

    shown = page.evaluate("Editor.state.doc.revision")
    page.evaluate("""() => { document.querySelector('.thumb[data-page="0"]').focus(); }""")
    f.thumb(page, 1).drag_to(f.thumb(page, 4))
    f.wait_message(page, "success", "1 page déplacée")
    assert json.loads(last("move"))["revision"] == shown


def test_supprimer_on_a_view_left_behind_deletes_nothing(page):
    f.open_doc(page, f.words_pdf())
    f.thumb(page, 2).click()
    _changed_behind_the_page(page)
    page.get_by_role("button", name="Supprimer", exact=True).click()
    f.wait_message(page, "error", STALE)
    expect(page.locator(".thumb")).to_have_count(4)  # the page shows the document of now
    state = f.doc_state(page)
    assert state["page_count"] == 4 and state["undo_label"] == "Suppression des pages"
    page.locator("body").press("Control+z")
    expect(page.locator(".thumb")).to_have_count(5)
    assert not f.doc_state(page)["can_undo"]  # one deletion only was made


def test_tourner_and_inserer_on_a_view_left_behind_change_nothing(page):
    f.open_doc(page, f.words_pdf())
    f.thumb(page, 2).click()
    _changed_behind_the_page(page)
    page.get_by_role("button", name="Tourner à gauche", exact=True).click()
    f.wait_message(page, "error", STALE)
    expect(page.locator(".thumb")).to_have_count(4)
    _changed_behind_the_page(page)
    f.pick(page, "Insérer un PDF", [("source.pdf", f.source_pdf(), PDF)])
    expect(page.locator(".thumb")).to_have_count(3)  # refused again: the page reads the document
    page.wait_for_timeout(300)
    state = f.doc_state(page)
    assert state["page_count"] == 3 and [p["rotation"] for p in state["pages"]] == [0, 0, 0]

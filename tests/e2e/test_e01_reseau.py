"""Network: a whole session of the page asks nothing from another host than the local server."""

from __future__ import annotations

from urllib.parse import urlsplit

from playwright.sync_api import expect

from fixtures import e01_pdfs


def test_session_requests_stay_on_local_server(ext_page, ui, fake_server, tmp_path):
    page = ext_page
    ui.open_bytes(page, "trois.pdf", e01_pdfs.multi_page_pdf())
    ui.wait_open(page, "trois.pdf", 3)
    page.get_by_role("button", name="Page 2", exact=True).click()
    page.get_by_role("button", name="Zoom avant").click()
    page.get_by_role("button", name="Ajuster à la largeur").click()
    page.get_by_role("button", name="Tamponner").click()
    page.get_by_role("button", name="Annuler", exact=True).click()
    page.locator("#btn-save-menu").click()
    page.get_by_role("menuitem", name="Enregistrer sous").click()
    page.get_by_label("Chemin du fichier").fill(str(tmp_path / "x.pdf"))
    page.get_by_role("button", name="Valider").click()
    expect(page.locator("#doc-modified")).to_be_hidden()
    page.wait_for_load_state("networkidle")
    hosts = {urlsplit(url).netloc for url in page.requests if not url.startswith("data:")}
    assert hosts == {f"127.0.0.1:{fake_server.port}"}, hosts
    assert len(page.requests) > 10


def test_page_has_no_external_reference(page):
    html = page.content()
    for marker in ("https://", "http://", "//fonts.", "cdn"):
        assert marker not in html.replace("http://www.w3.org", ""), marker

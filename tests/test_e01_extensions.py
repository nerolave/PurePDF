"""Extension contract (cadre_initial.md): each point proven by a fake module outside app/.

The fake module (tests/conftest.py, fake_extension) is a package of routes and a
folder with fake.js, written to a temporary folder and given to create_app, which
discovers them with the same code as the real modules of app/routes and app/static.
"""

from __future__ import annotations

from pathlib import Path

import httpx
import pymupdf
import pytest
from playwright.sync_api import expect

from app.engine import document
from fixtures import e01_pdfs

APP_DIR = Path(__file__).resolve().parents[1] / "app"


def _api(server, method, path, **kwargs):
    return httpx.request(method, server.url + path, headers=server.headers(), timeout=10, **kwargs)


def _open_in_page(page, name, data):
    with page.expect_file_chooser() as chooser:
        page.get_by_role("button", name="Ouvrir", exact=True).click()
    chooser.value.set_files(files=[{"name": name, "mimeType": "application/pdf", "buffer": data}])
    expect(page.locator("#doc-name")).to_have_text(name)


# ---- server side ----------------------------------------------------------------

def test_nothing_fake_lives_in_app(fake_extension):
    assert not list(APP_DIR.rglob("fake*"))
    assert not list(APP_DIR.rglob(f"{fake_extension['package']}*"))


def test_routes_of_the_fake_package_are_included(fake_server, make_server):
    document.open_bytes(e01_pdfs.simple_pdf(), name="r.pdf")
    assert _api(fake_server, "POST", "/api/fake/add-page").json()["page_count"] == 2
    # the same discovery without the extra package does not have them
    plain = make_server()
    assert _api(plain, "POST", "/api/fake/add-page").status_code == 404
    # and the fake routes are guarded like the others
    assert httpx.post(fake_server.url + "/api/fake/add-page").status_code == 403


def test_apply_through_a_fake_route_is_undoable(fake_server):
    document.open_bytes(e01_pdfs.simple_pdf(), name="a.pdf")
    info = _api(fake_server, "POST", "/api/fake/stamp", json={"text": "HELLO"}).json()
    assert info["modified"] and info["can_undo"] and info["undo_name"] == "stamp"
    with document.locked() as doc:
        assert "HELLO" in doc[0].get_text()
    _api(fake_server, "POST", "/api/document/undo")
    with document.locked() as doc:
        assert "HELLO" not in doc[0].get_text()


def test_failing_fake_operation_leaves_document(fake_server):
    document.open_bytes(e01_pdfs.multi_page_pdf(), name="f.pdf")
    r = _api(fake_server, "POST", "/api/fake/fail")
    assert r.status_code == 422
    assert r.json()["error"] == "operation_failed" and r.json()["operation"] == "broken"
    info = document.info()
    assert info["page_count"] == 3 and not info["modified"]


def test_before_save_hook_of_the_fake_module(fake_server, fake_extension, tmp_path):
    import sys

    document.open_bytes(e01_pdfs.simple_pdf(), name="h.pdf")
    _api(fake_server, "POST", "/api/fake/stamp", json={})
    target = tmp_path / "h.pdf"
    assert _api(fake_server, "POST", "/api/document/save", json={"path": str(target)}).status_code == 200
    module = sys.modules[f"{fake_extension['package']}.fake"]
    assert module.saved_titles
    assert pymupdf.open(target).metadata["keywords"] == "fake-before-save"
    with document.locked() as doc:
        assert doc.metadata["keywords"] != "fake-before-save"
    assert _api(fake_server, "POST", "/api/document/undo").json()["can_redo"]


def test_modules_lists_the_fake_script_not_core(fake_server):
    scripts = _api(fake_server, "GET", "/api/modules").json()["scripts"]
    assert "fake.js" in scripts and "core.js" not in scripts
    assert httpx.get(fake_server.url + "/static/fake.js").status_code == 200


# ---- page side -------------------------------------------------------------------

def test_script_loaded_after_core_tool_and_panel(make_page, fake_server):
    page = make_page(fake_server)
    log = page.evaluate("window.fakeLog")
    assert log["loadedAfterCore"] is True and log["panelRendered"] is True
    order = page.evaluate("Array.from(document.scripts).map(s => s.getAttribute('src'))")
    assert order.index("/static/core.js") < order.index("/static/fake.js")
    expect(page.get_by_role("button", name="Tamponner")).to_be_visible()
    panel = page.get_by_role("region", name="Panneau factice")
    expect(panel).to_be_visible()
    expect(panel).to_contain_text("Contenu du panneau factice")
    _open_in_page(page, "t.pdf", e01_pdfs.simple_pdf())
    page.get_by_role("button", name="Tamponner").click()
    expect(page.locator("#doc-modified")).to_be_visible()
    with document.locked() as doc:
        assert "STAMP" in doc[0].get_text()


def test_state_change_and_refresh(make_page, fake_server):
    page = make_page(fake_server)
    _open_in_page(page, "s.pdf", e01_pdfs.multi_page_pdf())
    page.get_by_role("button", name="Page 2").click()
    page.get_by_role("button", name="Zoom avant").click()
    changes = page.evaluate("window.fakeLog.changes")
    assert {"page": 1, "selection": [1], "zoom": 1} in changes
    assert changes[-1] == {"page": 1, "selection": [1], "zoom": 1.25}
    state = page.evaluate("({page: Editor.state.page, selection: Editor.state.selection, zoom: Editor.state.zoom, n: Editor.state.doc.page_count})")
    assert state == {"page": 1, "selection": [1], "zoom": 1.25, "n": 3}
    # an operation done outside the page: refresh() reloads thumbnails and page
    _api(fake_server, "POST", "/api/fake/add-page")
    expect(page.locator(".thumb")).to_have_count(3)
    page.evaluate("Editor.refresh()")
    expect(page.locator(".thumb")).to_have_count(4)
    expect(page.locator("#doc-pages")).to_have_text("4 pages")


@pytest.mark.parametrize("page_no, word", [(0, "droite"), (1, e01_pdfs.ROTATED_WORD)])
def test_on_page_click_gives_unrotated_points(make_page, fake_server, page_no, word):
    data = e01_pdfs.rotated_pdf()
    source = pymupdf.open(stream=data, filetype="pdf")[page_no]
    assert source.rotation == (0, 90)[page_no]
    box = next(w for w in source.get_text("words") if w[4] == word)
    center = pymupdf.Point((box[0] + box[2]) / 2, (box[1] + box[3]) / 2)
    shown = center * source.rotation_matrix  # where the word is on the displayed image

    page = make_page(fake_server)
    _open_in_page(page, "r.pdf", data)
    page.get_by_role("button", name=f"Page {page_no + 1}").click()
    page.wait_for_function("document.getElementById('page-image').complete")
    rect = page.locator("#page-image").bounding_box()
    scale = rect["width"] / source.rect.width
    page.mouse.click(rect["x"] + shown.x * scale, rect["y"] + shown.y * scale)
    clicks = page.evaluate("window.fakeLog.clicks")
    assert clicks and clicks[-1]["page"] == page_no
    x, y = clicks[-1]["x"], clicks[-1]["y"]
    assert box[0] <= x <= box[2] and box[1] <= y <= box[3], (x, y, box)


def test_pick_file_single_and_multiple(make_page, fake_server):
    page = make_page(fake_server)
    with page.expect_file_chooser() as chooser:
        page.evaluate("void (window.picked = Editor.pickFile({accept: '.pdf'}))")
    assert not chooser.value.is_multiple()
    chooser.value.set_files(files=[{"name": "a.pdf", "mimeType": "application/pdf", "buffer": b"%PDF"}])
    assert page.evaluate("window.picked.then(f => f.name)") == "a.pdf"
    with page.expect_file_chooser() as chooser:
        page.evaluate("void (window.picked = Editor.pickFile({accept: '.png', multiple: true}))")
    assert chooser.value.is_multiple()
    chooser.value.set_files(files=[{"name": n, "mimeType": "image/png", "buffer": b"x"} for n in ("1.png", "2.png")])
    assert page.evaluate("window.picked.then(fs => fs.map(f => f.name))") == ["1.png", "2.png"]


def test_pick_save_path_and_notify(make_page, fake_server):
    page = make_page(fake_server)
    page.evaluate("void (window.chosen = Editor.pickSavePath({suggested: 'C:/tmp/sortie.pdf'}))")
    field = page.get_by_label("Chemin du fichier")
    expect(field).to_have_value("C:/tmp/sortie.pdf")
    field.fill("D:/autre.pdf")
    page.get_by_role("button", name="Valider").click()
    assert page.evaluate("window.chosen") == "D:/autre.pdf"
    page.evaluate("void (window.chosen = Editor.pickSavePath({}))")
    page.locator("#save-dialog .dlg-f").get_by_role("button", name="Fermer", exact=True).click()
    assert page.evaluate("window.chosen") is None
    page.evaluate("Editor.notify('warning', 'Police de remplacement : Arial')")
    expect(page.locator(".message.warning")).to_have_text("Police de remplacement : Arial")
    expect(page.get_by_role("status", name="Messages")).to_contain_text("Police de remplacement")


def test_label_is_given_apart_from_the_internal_name(fake_server):
    document.open_bytes(e01_pdfs.simple_pdf(), name="l.pdf")
    info = _api(fake_server, "POST", "/api/fake/stamp", json={}).json()
    assert info["undo_name"] == "stamp" and info["undo_label"] == "Tampon"
    info = _api(fake_server, "POST", "/api/document/undo").json()
    assert info["redo_label"] == "Tampon" and info["undo_label"] is None
    r = _api(fake_server, "POST", "/api/fake/fail-labelled")
    assert r.status_code == 422 and r.json()["label"] == "Tampon raté"
    assert _api(fake_server, "POST", "/api/fake/fail").json()["label"] is None

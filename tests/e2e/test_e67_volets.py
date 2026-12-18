"""Step 67, points 1, 2, 3, 6 and 7: the panes fold against the edges and open as they were left.

Recipe: .claude/conv/editeur-pdf/recettes/67.md. The gestures are the real ones: the arrows, the
tabs at the edges, Tab then Entrée; the state kept is read back by a second page on the same
server and the same store of preferences, as at the next launch.
"""

from __future__ import annotations

import json

from playwright.sync_api import expect

from fixtures import e01_pdfs, e38_pdfs


def _open(page, ui):
    ui.open_bytes(page, "doc.pdf", e01_pdfs.simple_pdf())
    ui.wait_open(page, "doc.pdf", 1)


def _stage_width(page) -> float:
    return page.locator("#stage").bounding_box()["width"]


def test_point1_the_left_arrow_folds_the_pane_and_its_tab_opens_it(page, ui):
    _open(page, ui)
    arrow = page.get_by_role("button", name="Replier le volet de gauche", exact=True)
    tab = page.get_by_role("button", name="Rouvrir le volet de gauche", exact=True)
    expect(arrow).to_be_visible()
    expect(tab).to_be_hidden()
    # top right of the pane: in its head, at its right end
    pane = page.locator("nav.thumbs").bounding_box()
    box = arrow.bounding_box()
    assert box["y"] < pane["y"] + 48 and box["x"] + box["width"] > pane["x"] + pane["width"] - 30, (box, pane)
    wide = _stage_width(page)
    arrow.click()
    expect(page.locator("#app-frame")).to_have_attribute("data-e38-volet", "masque")
    expect(page.locator("nav.thumbs")).to_have_js_property("inert", True)
    expect(tab).to_be_visible()
    expect(tab).to_have_attribute("title", "Rouvrir le volet de gauche")
    assert _stage_width(page) > wide + 100, "the page did not take the width set free"
    # against the left edge of the page area
    assert abs(tab.bounding_box()["x"] - page.locator("#stage").bounding_box()["x"]) < 2
    tab.click()
    expect(page.locator("#app-frame")).to_have_attribute("data-e38-volet", "ouvert")
    expect(tab).to_be_hidden()
    expect(arrow).to_be_focused()


def test_point2_the_right_arrow_folds_the_panel_and_btn_side_is_gone(page, ui):
    _open(page, ui)
    assert page.locator("#btn-side").count() == 0
    arrow = page.locator("#side .panel-close:visible")
    expect(arrow).to_have_count(1)
    expect(arrow).to_have_accessible_name("Fermer le panneau")
    assert arrow.locator("use").get_attribute("href") == "#i-chevr"
    side = page.locator("#side").bounding_box()
    box = arrow.bounding_box()
    assert box["y"] < side["y"] + 60 and box["x"] + box["width"] > side["x"] + side["width"] - 40, (box, side)
    wide = _stage_width(page)
    arrow.click()
    expect(page.locator("#side")).to_be_hidden()
    assert _stage_width(page) > wide + 200
    tab = page.get_by_role("button", name="Rouvrir le panneau", exact=True)
    expect(tab).to_be_visible()
    expect(tab).to_be_focused()
    stage = page.locator("#stage").bounding_box()
    t = tab.bounding_box()
    assert abs(t["x"] + t["width"] - (stage["x"] + stage["width"])) < 2, (t, stage)
    tab.click()
    expect(page.locator("#side")).to_be_visible()
    expect(tab).to_be_hidden()


def test_point2_a_view_of_the_panel_has_its_arrow_too(page, ui):
    _open(page, ui)
    page.get_by_role("button", name="À propos", exact=True).click()
    expect(page.locator("#panel-slot-title")).to_have_text("À propos")
    page.locator("#side .panel-close:visible").click()
    expect(page.locator("#side")).to_be_hidden()
    page.get_by_role("button", name="Rouvrir le panneau", exact=True).click()
    expect(page.locator("#panel-slot-title")).to_have_text("À propos")


def test_point3_the_keyboard_folds_and_opens_both(page, ui):
    _open(page, ui)
    page.locator("#volet-gauche-replier").focus()
    page.keyboard.press("Enter")
    expect(page.locator("#app-frame")).to_have_attribute("data-e38-volet", "masque")
    expect(page.locator("#volet-gauche-languette")).to_be_focused()
    page.keyboard.press("Enter")
    expect(page.locator("#app-frame")).to_have_attribute("data-e38-volet", "ouvert")
    # the right one: Tab reaches the arrow of the panel, Entrée folds it, Entrée on its tab opens it
    page.locator("#side .panel-close:visible").focus()
    page.keyboard.press("Enter")
    expect(page.locator("#side")).to_be_hidden()
    expect(page.locator("#volet-droite-languette")).to_be_focused()
    page.keyboard.press("Enter")
    expect(page.locator("#side")).to_be_visible()
    # both tabs are reached by Tab once folded
    page.locator("#volet-gauche-replier").click()
    page.locator("#side .panel-close:visible").click()
    page.locator("#btn-select").focus()
    seen = set()
    for _ in range(60):
        page.keyboard.press("Tab")
        seen.add(page.evaluate("document.activeElement.id"))
        if {"volet-gauche-languette", "volet-droite-languette"} <= seen:
            break
    assert {"volet-gauche-languette", "volet-droite-languette"} <= seen, seen


def test_point6_the_state_of_the_panes_is_kept_for_the_next_launch(page, ui, make_page, server, _preferences_file):
    _open(page, ui)
    page.locator("#volet-gauche-replier").click()
    page.locator("#side .panel-close:visible").click()
    store = _preferences_file.parent / "fenetre.json"
    page.wait_for_function("() => true")
    for _ in range(40):
        if store.exists() and json.loads(store.read_text(encoding="utf-8")).get("volets") == {
                "gauche": "replie", "droite": "replie"}:
            break
        page.wait_for_timeout(100)
    assert json.loads(store.read_text(encoding="utf-8"))["volets"] == {"gauche": "replie", "droite": "replie"}
    again = make_page(server)
    expect(again.locator("#app-frame")).to_have_attribute("data-e38-volet", "masque")
    expect(again.locator("#app-frame")).to_have_attribute("data-volet", "ferme")
    expect(again.locator("#volet-gauche-languette")).to_be_visible()
    expect(again.locator("#volet-droite-languette")).to_be_visible()
    # opened again, kept open
    again.locator("#volet-gauche-languette").click()
    again.locator("#volet-droite-languette").click()
    for _ in range(40):
        if json.loads(store.read_text(encoding="utf-8")).get("volets") == {"gauche": "ouvert", "droite": "ouvert"}:
            break
        again.wait_for_timeout(100)
    third = make_page(server)
    expect(third.locator("#app-frame")).to_have_attribute("data-e38-volet", "ouvert")
    expect(third.locator("#app-frame")).to_have_attribute("data-volet", "ouvert")


def test_point7_a_pdf_with_bookmarks_opens_on_pages(page, ui, tmp_path):
    path = e38_pdfs.liens_pdf(tmp_path)
    page.evaluate("p => Editor._openPath(p)", str(path))
    ui.wait_open(page, "liens.pdf", e38_pdfs.PAGES)
    tabs = page.get_by_role("tablist", name="Volet de navigation")
    pages, marks = tabs.get_by_role("tab", name="Pages", exact=True), tabs.get_by_role("tab", name="Signets", exact=True)
    # the bookmarks are read (the tree is drawn), and still the pane stays on « Pages »
    page.wait_for_function("document.querySelectorAll('#e38-marks [role=treeitem]').length > 0")
    page.wait_for_timeout(300)
    expect(pages).to_have_attribute("aria-selected", "true")
    expect(page.locator("#thumbnails .thumb").first).to_be_visible()
    marks.click()
    expect(marks).to_have_attribute("aria-selected", "true")
    expect(page.locator("#e38-marks [role=treeitem]").first).to_be_visible()

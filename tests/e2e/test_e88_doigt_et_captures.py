"""Step 88: the finger, and the captures of the recipe in both themes.

The captures go to ``EDITEUR_PDF_CAPTURES`` (a folder of the test otherwise).
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from playwright.sync_api import expect

from bandeaux import close_banners
from fixtures import e33_pdfs as F

from test_e71_glisser_au_doigt import centre, finger_page, slide, tap  # noqa: F401
from test_e88_annoter import SECRET, add_comment, click_word, open_lesson, pane, pick, tool, wait_items, word


def test_a_finger_highlights_scrolls_and_comments(finger_page, server, ui):  # noqa: F811
    page = finger_page
    page.set_viewport_size({"width": 900, "height": 420})
    open_lesson(page, server, pages=3)
    ui.open_task(page, "Annoter")
    tap(page, *centre(tool(page, "Surligner").bounding_box()))
    pill = page.locator("#tool-pill")
    expect(pill).to_be_visible()
    tap(page, *centre(pill.get_by_role("button", name="Vert").bounding_box()))
    F.wait_layer(page)
    a, b = word(page, "ventricule").bounding_box(), word(page, "gauche").bounding_box()
    slide(page, (a["x"] + 2, a["y"] + a["height"] / 2), (b["x"] + b["width"] - 1, b["y"] + b["height"] / 2))
    made = wait_items(page, 1)
    assert (made[0]["tone"], made[0]["excerpt"]) == ("green", "ventricule gauche")
    # a slide off the words scrolls and marks nothing
    F.wait_layer(page)
    slot = page.locator('.page-slot[data-page="0"]').bounding_box()
    x = slot["x"] + slot["width"] - 30
    before = page.evaluate("document.getElementById('viewer').scrollTop")
    top = page.locator("#viewer").bounding_box()["y"]
    slide(page, (x, top + 230), (x, top + 90))
    page.wait_for_function("t => document.getElementById('viewer').scrollTop > t", arg=before)
    assert len(wait_items(page, 1)) == 1
    page.keyboard.press("Escape")
    page.evaluate("document.getElementById('viewer').scrollTop = 0")
    tool(page, "Nouveau commentaire").scroll_into_view_if_needed()
    tap(page, *centre(tool(page, "Nouveau commentaire").bounding_box()))
    slot = page.locator('.page-slot[data-page="0"]').bounding_box()
    tap(page, slot["x"] + slot["width"] - 60, slot["y"] + 120)
    add_comment(page, "Au doigt")
    assert [i["text"] for i in wait_items(page, 2) if i["kind"] == "note"] == ["Au doigt"]


def folder(tmp_path) -> Path:
    target = Path(os.environ.get("EDITEUR_PDF_CAPTURES") or tmp_path / "captures")
    target.mkdir(parents=True, exist_ok=True)
    return target


@pytest.mark.parametrize("theme", ["clair", "sombre"])
def test_captures(page, server, ui, tmp_path, theme):
    where = folder(tmp_path)
    if page.evaluate("document.documentElement.dataset.theme") != theme:
        page.get_by_role("button", name="Changer de thème").click()
        page.wait_for_function("(t) => document.documentElement.dataset.theme === t", arg=theme)

    def shot(name):
        page.wait_for_timeout(350)
        page.screenshot(path=str(where / f"{name}-{theme}.png"))

    open_lesson(page, server)
    ui.open_task(page, "Annoter")
    close_banners(page)
    shot("1-vide")
    for i, (first, last, colour) in enumerate((("ventricule", "sang", "Jaune"), ("systole", "contraction", "Vert"), ("valve", "mitrale", "Rose"))):
        if not page.evaluate("Editor.annoter.armed()"):
            tool(page, "Surligner").click()
        page.locator("#tool-pill").get_by_role("button", name=colour).click()
        pick(page, first, last)
        wait_items(page, i + 1)
    shot("2-outil")
    page.keyboard.press("Escape")
    pick(page, "coeur", "coeur")
    tool(page, "Raturer").click()
    wait_items(page, 4)
    pick(page, "oreillette", "oreillette")
    tool(page, "Nouveau commentaire").click()
    page.get_by_role("dialog").get_by_label("Commentaire", exact=True).fill("Revoir le schéma du cours sur les oreillettes, page 12.")
    shot("3-commentaire")
    add_comment(page, "Revoir le schéma du cours sur les oreillettes, page 12.")
    wait_items(page, 5)
    pick(page, "aorte", "aorte")
    tool(page, "Nouveau commentaire").click()
    box = page.get_by_role("dialog")
    box.get_by_label("Commentaire", exact=True).fill("Question tombée en 2024.")
    box.get_by_label("Note privée, lisible").check()
    shot("4-note-privee")
    add_comment(page, "Question tombée en 2024.", SECRET)
    wait_items(page, 6)
    close_banners(page)
    shot("5-volet")
    pane(page).get_by_role("button", name="Verrouiller les notes privées").click()
    pane(page).get_by_role("button", name="Ouvrir les notes privées").click()
    shot("6-ouvrir")
    page.keyboard.press("Escape")
    F.wait_layer(page)
    click_word(page, "ventricule")
    expect(page.locator("#sel-menu")).to_be_visible()
    shot("7-menu")
    page.keyboard.press("Escape")
    pane(page).get_by_text("Couleurs et auteur").click()
    pane(page).locator("#annot-author").scroll_into_view_if_needed()
    shot("8-reglages")
    page.set_viewport_size({"width": 760, "height": 560})
    tool(page, "Surligner").click()
    shot("9-etroit")

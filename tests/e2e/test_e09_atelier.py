"""Step 09, the base of the "Atelier" interface in Chromium.

Recipe points proven here: 3 (bar of 48 px, rail of six tasks in order, one task shown at
a time, panel closed and reopened), 4 (command rows: exact name, sentence linked by
aria-describedby and kept out of the name), 5 (the save dot after a change), 6 (every
command of the inventory reached through the rail and clickable by its exact name),
7 (no horizontal scroll at 1024 x 720 and 1440 x 900, targets of 32 px at least,
keyboard walk of the rail), 11 (empty screen and its button), 12 (clair at start, the
choice kept after a reload, written to the preferences file of the test).
"""

from __future__ import annotations

import json

import pytest
from playwright.sync_api import expect

from fixtures import e01_pdfs
from volet_droit import PanelToggle

# Step 13 added the task « Protection » between « Structure » and « Convertir ».
TASKS = ["Pages", "Ajouter", "Annoter", "Corriger", "Formulaire", "Structure", "Protection", "Convertir"]

# Same lists as tests/test_e09_interface.py (RAIL_COMMANDS, RAIL_PANELS), which ties them
# to the inventory of maquette/notes.md.
RAIL_COMMANDS = {
    "Pages": ["Tourner à gauche", "Tourner à droite", "Supprimer", "Insérer un PDF", "Présentation"],
    "Ajouter": ["Texte", "Signature", "Cocher"],
    "Corriger": ["Corriger le texte", "Modifier la ligne", "Modifier le paragraphe", "Reconnaissance Textuelle du document (OCR)",
                 "Corriger le scan"],
    "Convertir": ["Images vers PDF", "PDF vers images", "PDF vers Word"],
}
STRUCTURE_SECTIONS = ["Métadonnées", "Protection", "Caviardages en attente", "Signets", "Polices", "Objets"]
# « Enregistrer sous » lives in the menu of « Enregistrer » since 2026-12-10 (test_fix_menu_enregistrer.py)
TOP_BAR = ["Ouvrir", "Enregistrer", "Annuler", "Rétablir"]
ZOOM = ["Zoom arrière", "Zoom avant", "Ajuster à la largeur"]


def _rail(page):
    return page.get_by_role("navigation", name="Tâches")


def _open_doc(page, ui, pages=3):
    data = e01_pdfs.multi_page_pdf() if pages == 3 else e01_pdfs.simple_pdf()
    ui.open_bytes(page, "atelier.pdf", data)
    ui.wait_open(page, "atelier.pdf", pages)


def _uncovered(page, locator) -> bool:
    """The centre of the element is the element itself (or inside it): nothing covers it."""
    return locator.evaluate("""(el) => {
        const r = el.getBoundingClientRect();
        const hit = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
        return !!hit && (hit === el || el.contains(hit));
    }""")


def test_top_bar_is_48_px_with_the_file_and_history_commands(page):
    box = page.locator("#toolbar").bounding_box()
    assert box["height"] == pytest.approx(48, abs=0.5) and box["y"] == 0
    bar = page.get_by_role("toolbar", name="Barre d'outils")
    for name in TOP_BAR:
        expect(bar.get_by_role("button", name=name, exact=True)).to_be_visible()
    # Annuler and Rétablir are icons: their name stays, their tooltip names the shortcut
    expect(page.locator("#btn-undo")).to_have_attribute("title", "Annuler (Ctrl+Z)")
    expect(page.locator("#btn-redo")).to_have_attribute("title", "Rétablir (Ctrl+Y)")
    assert page.locator("#btn-undo svg").count() == 1


def test_rail_holds_the_six_tasks_in_order_pages_first(page):
    names = _rail(page).locator("button[data-task]").evaluate_all(
        "(bs) => bs.filter((b) => b.getClientRects().length).map((b) => b.textContent.trim())")
    assert names == TASKS
    expect(_rail(page).get_by_role("button", name="Pages", exact=True)).to_have_attribute("aria-pressed", "true")
    expect(page.locator("#task-title")).to_have_text("Pages")
    for name in ("Changer de thème",):  # step 67: #btn-side left the rail
        expect(_rail(page).get_by_role("button", name=name, exact=True)).to_be_visible()


def test_one_task_at_a_time(page, ui):
    _open_doc(page, ui)
    side = page.locator("#side")
    for task in TASKS:
        ui.open_task(page, task)
        pressed = _rail(page).locator('button[aria-pressed="true"]')
        expect(pressed).to_have_count(1)
        expect(pressed).to_have_text(task)
        for other, commands in RAIL_COMMANDS.items():
            for name in commands:
                target = side.get_by_role("button", name=name, exact=True)
                if other == task:
                    expect(target).to_be_visible()
                else:
                    expect(target).to_be_hidden()
    ui.open_task(page, "Pages")
    expect(page.locator("#panel-structure")).to_be_hidden()
    expect(page.locator("#panel-form")).to_be_hidden()


@pytest.mark.parametrize("task", list(RAIL_COMMANDS))
def test_each_command_of_the_inventory_is_reached_by_the_rail(page, ui, task):
    _open_doc(page, ui)
    for name in RAIL_COMMANDS[task]:
        assert ui.task_of_command(page, name) == task, name
        ui.open_task(page, task)
        button = page.locator("#side").get_by_role("button", name=name, exact=True)
        expect(button).to_have_count(1)
        expect(button).to_be_visible()
        button.scroll_into_view_if_needed()
        assert _uncovered(page, button), f"{name} is covered"


def test_form_and_structure_panels_live_in_their_tasks(page, ui):
    _open_doc(page, ui)
    ui.open_task(page, "Formulaire")
    expect(page.locator("#panel-form")).to_be_visible()
    expect(page.locator("#panel-form").get_by_role("heading", name="Formulaire", exact=True)).to_be_visible()
    ui.open_task(page, "Structure")
    panel = page.locator("#panel-structure")
    expect(panel).to_be_visible()
    for name in STRUCTURE_SECTIONS:
        expect(panel.get_by_text(name, exact=True).first).to_be_attached()
    expect(page.locator("#panel-form")).to_be_hidden()


def test_zoom_pill_names_its_commands(page, ui):
    _open_doc(page, ui)
    pill = page.get_by_role("group", name="Zoom")
    for name in ZOOM:
        expect(pill.get_by_role("button", name=name, exact=True)).to_be_enabled()
    expect(page.get_by_label("Facteur de zoom", exact=True)).to_have_text("100 %")
    expect(page.locator("#zoom-page")).to_have_text("1")
    pill.get_by_role("button", name="Zoom avant", exact=True).click()
    expect(page.get_by_label("Facteur de zoom", exact=True)).not_to_have_text("100 %")


def test_a_command_row_has_name_icon_and_linked_sentence(page):
    rows = page.locator("#extra-tools .cmd")
    assert rows.count() >= 15
    for i in range(rows.count()):
        row = rows.nth(i)
        name = row.get_attribute("aria-label")
        hint_id = row.get_attribute("aria-describedby")
        assert name and hint_id, row.evaluate("(b) => b.id")
        hint = page.locator(f"#{hint_id}")
        expect(hint).to_have_count(1)
        sentence = hint.text_content().strip()
        assert sentence and sentence not in name, (name, sentence)
        assert row.locator("svg").count() >= 1, name
    # the accessible name is the label alone, the sentence its description
    left = page.locator("#side").get_by_role("button", name="Tourner à gauche", exact=True)
    expect(left).to_have_accessible_name("Tourner à gauche")
    expect(left).to_have_accessible_description(page.locator("#tool-rotate-left-hint").text_content().strip())


def test_save_dot_after_a_change(page, ui):
    _open_doc(page, ui)
    expect(page.locator("#save-dot")).to_be_hidden()
    ui.click_command(page, "Tourner à droite")
    expect(page.locator("#save-dot")).to_be_visible()
    expect(page.locator("#doc-modified")).to_be_visible()


def test_empty_screen_and_its_button(page, ui):
    empty = page.locator("#empty-state")
    expect(empty).to_be_visible()
    big = empty.get_by_role("button", name="Ouvrir un PDF", exact=True)
    expect(big).to_be_visible()
    box = big.bounding_box()
    assert box["height"] >= 40
    with page.expect_file_chooser() as chooser:
        big.click()
    chooser.value.set_files(files=[{"name": "vide.pdf", "mimeType": "application/pdf",
                                    "buffer": e01_pdfs.simple_pdf()}])
    ui.wait_open(page, "vide.pdf", 1)
    expect(empty).to_be_hidden()


def test_theme_is_clair_at_start_and_the_toggle_is_kept(page, _preferences_file):
    html = page.locator("html")
    expect(html).to_have_attribute("data-theme", "clair")
    assert not _preferences_file.exists()
    background = page.evaluate("getComputedStyle(document.body).backgroundColor")
    _rail(page).get_by_role("button", name="Changer de thème", exact=True).click()
    expect(html).to_have_attribute("data-theme", "sombre")
    assert page.evaluate("getComputedStyle(document.body).backgroundColor") != background
    for _ in range(50):
        if _preferences_file.exists():
            break
        page.wait_for_timeout(100)
    assert json.loads(_preferences_file.read_text(encoding="utf-8")) == {"theme": "sombre"}
    page.reload()
    page.wait_for_function("window.Editor && Editor.ready")
    page.evaluate("Editor.ready")
    expect(html).to_have_attribute("data-theme", "sombre")
    _rail(page).get_by_role("button", name="Changer de thème", exact=True).click()
    expect(html).to_have_attribute("data-theme", "clair")


def test_panel_closed_then_reopened(page, ui):
    _open_doc(page, ui)
    toggle = PanelToggle(page)  # step 67: the arrow of the panel, then its tab
    width_open = page.locator("#stage").bounding_box()["width"]
    toggle.click()
    expect(page.locator("#side")).to_be_hidden()
    expect(page.locator("#volet-droite-languette")).to_have_attribute("aria-expanded", "false")
    assert page.locator("#stage").bounding_box()["width"] > width_open + 200
    toggle.click()
    expect(page.locator("#side")).to_be_visible()
    expect(page.locator("#side").get_by_role("button", name="Tourner à gauche", exact=True)).to_be_visible()
    # choosing a task reopens a closed panel too
    toggle.click()
    ui.open_task(page, "Convertir")
    expect(page.locator("#side")).to_be_visible()


@pytest.mark.parametrize("size", [(1024, 720), (1440, 900)])
def test_no_horizontal_scroll(page, ui, size):
    page.set_viewport_size({"width": size[0], "height": size[1]})
    _open_doc(page, ui)
    for task in TASKS:
        ui.open_task(page, task)
        overflow = page.evaluate("""() => [document.documentElement.scrollWidth - innerWidth,
                                           document.body.scrollWidth - innerWidth]""")
        assert max(overflow) <= 0, (task, overflow)
        assert page.locator("#rail").bounding_box()["x"] + page.locator("#rail").bounding_box()["width"] <= size[0] + 0.5


def test_targets_are_32_px_at_least(page, ui):
    page.set_viewport_size({"width": 1024, "height": 720})
    _open_doc(page, ui)
    small = []
    for task in TASKS:
        ui.open_task(page, task)
        small += page.evaluate("""() => [...document.querySelectorAll(
                '#toolbar button, #rail button, #zoom-pill button, #extra-tools .cmd, #thumbnails .thumb')]
            .filter((b) => b.getClientRects().length)
            .map((b) => [b.getAttribute('aria-label') || b.textContent.trim(), b.getBoundingClientRect()])
            .filter(([, r]) => r.width < 32 || r.height < 32)
            .map(([n, r]) => n + ' ' + Math.round(r.width) + 'x' + Math.round(r.height))""")
    assert not sorted(set(small))


def test_keyboard_walk_of_the_rail(page):
    rail = _rail(page)
    first = rail.get_by_role("button", name="Pages", exact=True)
    first.focus()
    order = []
    for _ in range(len(TASKS) + 5):  # the last one wraps to the first
        order.append(page.evaluate("document.activeElement.getAttribute('aria-label') || "
                                   "document.activeElement.textContent.trim()"))
        page.keyboard.press("ArrowDown")
    assert order == TASKS + ["Suggérez une amélioration", "À propos", "Changer de thème", "Options", "Pages"]  # step 67: no #btn-side
    page.keyboard.press("End")
    expect(rail.get_by_role("button", name="Options", exact=True)).to_be_focused()
    page.keyboard.press("Home")
    expect(first).to_be_focused()
    page.keyboard.press("ArrowUp")
    expect(rail.get_by_role("button", name="Options", exact=True)).to_be_focused()
    # Tab reaches the tasks as well, and Entrée or Espace chooses one
    first.focus()
    page.keyboard.press("Tab")
    ajouter = rail.get_by_role("button", name="Ajouter", exact=True)
    expect(ajouter).to_be_focused()
    page.keyboard.press("Enter")
    expect(ajouter).to_have_attribute("aria-pressed", "true")
    page.keyboard.press("Tab")   # step 88: « Annoter » comes between the two
    page.keyboard.press("Tab")
    page.keyboard.press("Space")
    expect(rail.get_by_role("button", name="Corriger", exact=True)).to_have_attribute("aria-pressed", "true")
    expect(page.locator("#task-title")).to_have_text("Corriger")


def test_no_request_leaves_the_local_server(page, ui, server):
    _open_doc(page, ui)
    for task in TASKS:
        ui.open_task(page, task)
    assert all(url.startswith(server.url) or url.startswith("data:") or url.startswith("blob:")
               for url in page.requests), [u for u in page.requests if not u.startswith(server.url)]

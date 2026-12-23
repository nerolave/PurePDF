"""Step 49, the palette of commands opened by Ctrl+K (recette 49, points 7 to 9), by Playwright
without a real window. Each test names the point it holds.

The list of the recent files is the real one of step 47 (GET /api/recents of
app/routes/recents.py), filled the way the application fills it (POST /api/recents/open), in the
folder of preferences of the test. It was a fake route before step 47 existed; the real route,
found first, hid it once step 47 was merged.

Since step 86 the palette is the field « Rechercher » of the top bar and its panel, in its mode of the
commands (Ctrl+K).
"""

from __future__ import annotations

import httpx
import pytest
from playwright.sync_api import expect

from fixtures import e49_pdfs as F
from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401 - autouse: never the real folder of the preferences

PALETTE = '#find-panel[data-mode="commands"]'
FIELD = "#find-input"
OPTIONS = "#palette-list [role=option]"


def _open(page, ui, data=None, name="palette.pdf", pages=5):
    ui.open_bytes(page, name, data or F.mixed())
    ui.wait_open(page, name, pages)


def _palette(page):
    page.keyboard.press("Control+k")
    expect(page.locator(PALETTE)).to_be_visible()
    expect(page.locator(FIELD)).to_be_focused()


def _chosen(page):
    return page.evaluate("""() => {
      const id = document.getElementById('find-input').getAttribute('aria-activedescendant');
      const li = id && document.getElementById(id);
      return li ? li.querySelector('span').textContent : null;
    }""")


def test_point7_typing_filters_arrows_choose_enter_runs_escape_closes(page, ui):
    _open(page, ui)
    page.locator("#btn-zoom-in").focus()
    _palette(page)
    page.locator(FIELD).fill("sig")
    expect(page.locator(OPTIONS).filter(has_text="Signature").first).to_be_visible()
    names = page.locator(OPTIONS).all_text_contents()
    assert all("sig" in n.lower() for n in names), names
    # case and accents ignored
    page.locator(FIELD).fill("RETABLIR")
    expect(page.locator(OPTIONS).first).to_have_text("Rétablir")
    page.locator(FIELD).fill("zoom")
    assert _chosen(page) == "Zoom avant"
    page.keyboard.press("ArrowDown")
    assert _chosen(page) == "Zoom arrière"
    page.keyboard.press("ArrowUp")
    assert _chosen(page) == "Zoom avant"
    page.keyboard.press("Escape")
    expect(page.locator(PALETTE)).to_be_hidden()
    assert page.evaluate("document.activeElement.id") == "btn-zoom-in"
    # Entrée runs the command chosen as its button does
    zoom = page.evaluate("Editor.state.zoom")
    _palette(page)
    page.locator(FIELD).fill("zoom avant")
    page.keyboard.press("Enter")
    expect(page.locator(PALETTE)).to_be_hidden()
    page.wait_for_function(f"Editor.state.zoom > {zoom} + 0.01")
    _palette(page)
    page.locator(FIELD).fill("signature")
    page.keyboard.press("Enter")
    expect(page.get_by_role("dialog", name="Signature")).to_be_visible()


def test_point7_a_command_unavailable_without_a_document_is_greyed(page, ui):
    _palette(page)
    page.locator(FIELD).fill("enregistrer sous")
    option = page.locator(OPTIONS).filter(has_text="Enregistrer sous").first
    expect(option).to_have_attribute("aria-disabled", "true")
    assert option.evaluate("(li) => getComputedStyle(li).opacity") != "1"
    page.locator(FIELD).fill("signature")
    expect(page.locator(OPTIONS).first).to_have_attribute("aria-disabled", "true")
    page.keyboard.press("Enter")
    expect(page.locator(PALETTE)).to_be_visible()   # Entrée runs nothing
    expect(page.get_by_role("dialog", name="Signature")).to_be_hidden()
    page.locator(FIELD).fill("ouvrir")
    expect(page.locator(OPTIONS).first).not_to_have_attribute("aria-disabled", "true")


def test_point8_a_number_proposes_going_to_the_page(page, ui):
    _open(page, ui)
    _palette(page)
    page.locator(FIELD).fill("4")
    first = page.locator(OPTIONS).first
    expect(first).to_have_text("Aller à la page 4")
    page.keyboard.press("Enter")
    expect(page.locator(PALETTE)).to_be_hidden()
    page.wait_for_function("Editor.state.page === 3")
    page.wait_for_function("""() => { const v = document.getElementById('viewer').getBoundingClientRect();
      const s = document.querySelector('.page-slot[data-page="3"]').getBoundingClientRect();
      return s.top >= v.top - 1 && s.top < v.top + 120; }""")
    _palette(page)
    page.locator(FIELD).fill("9")
    expect(page.locator(OPTIONS).first).to_contain_text("Aller à la page 9")
    expect(page.locator(OPTIONS).first).to_contain_text("le document a 5 pages")
    expect(page.locator(OPTIONS).first).to_have_attribute("aria-disabled", "true")


@pytest.fixture
def recents_server(server):
    """The real application and a way to put a file in its real list of the recent files."""
    def record(path):
        got = httpx.post(server.url + "/api/recents/open", json={"path": str(path)},
                         headers=server.headers(), timeout=20)
        assert got.status_code == 200, got.text

    return server, record


def test_point8_a_recent_file_is_proposed_when_the_list_exists(make_page, recents_server, tmp_path):
    server, record = recents_server
    folder = tmp_path / "essai"
    folder.mkdir()
    target = folder / "rapport_trimestriel.pdf"
    target.write_bytes(F.mixed())
    record(target)
    page = make_page(server)
    page.locator("#viewer").focus()
    _palette(page)
    page.locator(FIELD).fill("trimes")
    option = page.locator(OPTIONS).filter(has_text="rapport_trimestriel.pdf")
    expect(option).to_have_count(1)
    # the real list names the whole folder (the fake route gave « essai » alone)
    expect(option).to_have_text("Ouvrir rapport_trimestriel.pdf" + str(folder))
    page.keyboard.press("Enter")
    expect(page.locator("#doc-name")).to_have_text("rapport_trimestriel.pdf")


def test_point8_without_the_list_nothing_is_proposed_and_nothing_said(page, ui):
    _open(page, ui)
    _palette(page)
    page.locator(FIELD).fill("palette")
    expect(page.locator("#find-said")).to_have_text("Aucune commande ne correspond.")
    # the only thing left is to look for the text itself (step 86)
    expect(page.locator(OPTIONS)).to_have_text(["Chercher « palette » dans le document"])
    assert [u for u in page.requests if u.endswith("/api/recents")]
    expect(page.locator("#messages .message.error")).to_have_count(0)


def test_point9_a_text_being_typed_keeps_ctrl_f_and_ctrl_k(page, ui):
    _open(page, ui)
    ui.command(page, "Texte").click()
    box = page.locator("#page-image").bounding_box()
    page.mouse.click(box["x"] + box["width"] * 0.5, box["y"] + box["height"] * 0.6)
    area = page.get_by_label("Texte à ajouter")
    expect(area).to_be_focused()
    page.keyboard.type("Bonjour")
    page.keyboard.press("Control+f")
    page.keyboard.press("Control+k")
    expect(page.locator("#find-panel")).to_be_hidden()
    expect(page.locator(PALETTE)).to_be_hidden()
    expect(area).to_be_focused()
    page.keyboard.type(" vous")
    expect(area).to_contain_text("Bonjour vous")


def test_point9_a_key_a_control_already_took_is_left_to_it(page, ui):
    _open(page, ui)
    page.evaluate("""() => document.getElementById('viewer').addEventListener('keydown', (e) => {
      if (e.ctrlKey && (e.key === 'f' || e.key === 'k')) e.preventDefault(); })""")
    page.locator("#viewer").focus()
    page.keyboard.press("Control+f")
    page.keyboard.press("Control+k")
    expect(page.locator("#find-panel")).to_be_hidden()
    expect(page.locator(PALETTE)).to_be_hidden()


def test_point9_other_keys_keep_their_meaning(page, ui):
    _open(page, ui)
    # Ctrl+Z still undoes after a search, Échap of the palette quits no tool
    ui.click_command(page, "Tourner à droite")
    page.wait_for_function("Editor.state.doc.modified === true")
    page.locator("#viewer").focus()
    page.keyboard.press("Control+f")
    page.locator("#find-input").fill("girafe")
    expect(page.locator("#find-count")).to_have_text("1 sur 1")
    page.keyboard.press("Escape")
    page.locator("#viewer").focus()
    page.keyboard.press("Control+z")
    page.wait_for_function("Editor.state.doc.modified === false")
    ui.command(page, "Texte").click()
    expect(page.locator("#tool-pill")).to_be_visible()
    _palette(page)
    page.keyboard.press("Escape")
    expect(page.locator(PALETTE)).to_be_hidden()
    expect(page.locator("#tool-pill")).to_be_visible()
    # Ctrl+O still opens a file
    with page.expect_file_chooser():
        page.keyboard.press("Control+o")


# What a user sees change: a document, a dialog, the theme, the panel shown or hidden, the text of
# the panel, the task chosen, a tool armed, an error. The palette itself is left out.
_SEEN = """() => ({
  doc: !!Editor.state.doc,
  dialogs: [...document.querySelectorAll('dialog[open]')].map((d) => d.id || d.getAttribute('aria-label')).sort(),
  side: document.getElementById('side').innerText,
  task: [...document.querySelectorAll('button[aria-pressed=true]')].map((b) => b.id || b.textContent).sort(),
  html: JSON.stringify(document.documentElement.dataset) + document.documentElement.className,
  body: JSON.stringify(document.body.dataset) + document.body.className,
  frame: JSON.stringify(document.getElementById('app-frame').dataset),
  pill: !!document.getElementById('tool-pill') && !document.getElementById('tool-pill').hidden
        && getComputedStyle(document.getElementById('tool-pill')).display !== 'none',
  errors: document.querySelectorAll('#messages .message.error').length,
})"""


def _rows_of(page):
    return page.evaluate("""() => [...document.querySelectorAll('#palette-list [role=option]')].map(
        (li) => ({name: li.querySelector('span').textContent, disabled: li.getAttribute('aria-disabled') === 'true'}))""")


def _useful(before, after):
    # Useful: a document, a dialog, the theme, the panel shown or hidden, or a view of the panel
    # under the same task (« À Propos »). Only opening a task or arming a tool, with no page to
    # work on, is not (defect B04: « Modifier la ligne » opened the task Corriger and no more).
    changed = {k for k in before if before[k] != after[k]}
    return bool(changed & {"doc", "dialogs", "html", "body", "frame"}) or (
        "side" in changed and "task" not in changed)


def _palette_settled(page):
    # the palette lists again once GET /api/recents answers: click a row only after that
    with page.expect_response(lambda r: r.url.endswith("/api/recents")):
        _palette(page)
    page.evaluate("() => new Promise((ok) => setTimeout(ok, 0))")


def test_point7_without_a_document_every_active_command_does_something_and_no_greyed_one_runs(
        make_server, make_page):
    server = make_server()
    page = make_page(server)
    assert page.evaluate("Editor.state.doc") is None
    _palette(page)
    rows = _rows_of(page)
    page.keyboard.press("Escape")
    assert len(rows) > 20 and any(r["disabled"] for r in rows) and any(not r["disabled"] for r in rows), rows
    faults = []

    # every greyed command: a click on its row leaves the palette open and changes nothing
    chooser = []
    page.on("filechooser", lambda fc: chooser.append(fc))
    for i, row in enumerate(rows):
        if not row["disabled"]:
            continue
        before = page.evaluate(_SEEN)
        _palette_settled(page)
        page.locator(OPTIONS).nth(i).click(force=True)   # aria-disabled: Playwright would refuse it
        page.wait_for_timeout(300)
        if not page.locator(PALETTE).is_visible():
            faults.append(f"greyed « {row['name']} » closed the palette")
        page.keyboard.press("Escape")
        after = page.evaluate(_SEEN)
        if after != before or chooser:
            faults.append(f"greyed « {row['name']} » ran: {before} -> {after}, file chooser {bool(chooser)}")
        chooser.clear()

    # every active command, on a fresh page: something visible happens, no error; the document of
    # the engine outlives the page, so one a command opened is closed after it
    for i, row in enumerate(rows):
        if row["disabled"]:
            continue
        fresh = make_page(server)
        picked = []
        fresh.on("filechooser", lambda fc: picked.append(fc))
        assert fresh.evaluate("Editor.state.doc") is None
        _palette_settled(fresh)
        before = fresh.evaluate(_SEEN)
        assert fresh.locator(OPTIONS).nth(i).text_content().startswith(row["name"])
        fresh.locator(OPTIONS).nth(i).click()
        after = before
        for _ in range(50):
            fresh.wait_for_timeout(100)
            after = fresh.evaluate(_SEEN)
            if picked or _useful(before, after) or after["errors"]:
                break
        if after["errors"]:
            faults.append(f"active « {row['name']} » showed an error")
        elif not picked and not _useful(before, after):
            faults.append(f"active « {row['name']} » did nothing useful: {before} -> {after}")
        if after["doc"]:
            fresh.keyboard.press("Escape")
            fresh.locator("#btn-close").click()
            fresh.wait_for_function("!Editor.state.doc")
        fresh.close()
    assert not faults, "\n".join(faults)

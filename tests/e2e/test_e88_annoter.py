"""Step 88: the highlighter, the strike-out and the pane « Commentaires », as a user has them."""

from __future__ import annotations

import pymupdf
import pytest
from playwright.sync_api import expect

from bandeaux import close_banners
from fixtures import e33_pdfs as F
from fixtures.e88_pdfs import foreign_pdf, lesson_pdf

SECRET = "motdepasse-e88"


def open_lesson(page, server, data=None, pages=1):
    F.open_pdf(page, server, data or lesson_pdf(pages), "cours.pdf", pages)


def word(page, text, n=0):
    return F.words(page, n).filter(has_text=text).first


def pick(page, first, last, n=0):
    F.wait_layer(page, n)
    F.drag_select(page, word(page, first, n), word(page, last, n))


def click_word(page, text, n=0, **how):
    """By the mouse: the words take the pointer once it is over them (selection.js)."""
    b = word(page, text, n).bounding_box()
    page.mouse.click(b["x"] + b["width"] / 2, b["y"] + b["height"] / 2, **how)


def chosen(page) -> list[str]:
    """The words selected: the layer holds no space between two of them."""
    return page.evaluate("[...document.querySelectorAll('.sel-w')].filter(w => getSelection().containsNode(w, true)).map(w => w.textContent)")


def items(page):
    return page.evaluate("fetch('/api/annoter/list', {headers: {'X-Editor-Token': "
                         "new URLSearchParams(location.hash.slice(1)).get('token')}}).then(r => r.json()).then(d => d.items)")


def wait_items(page, n):
    page.wait_for_function("n => { const l = Editor.annoter.items(); return l && l.length === n; }", arg=n)
    return items(page)


def pane(page):
    return page.locator("#panel-annoter")


def tool(page, name):
    return pane(page).get_by_role("button", name=name, exact=True)


def add_comment(page, text, secret=None):
    box = page.get_by_role("dialog")
    expect(box).to_be_visible()
    box.get_by_label("Commentaire", exact=True).fill(text)
    if secret:
        box.get_by_label("Note privée, lisible").check()
        box.get_by_label("Mot de passe (8").fill(secret)
        box.get_by_label("Le même mot de passe").fill(secret)
    box.get_by_role("button", name="Ajouter", exact=True).click()
    expect(box).to_be_hidden()


# ---- points 1 and 2 -------------------------------------------------------------------------

def test_a_passage_selected_then_the_command(page, server, ui):
    open_lesson(page, server)
    ui.open_task(page, "Annoter")
    pick(page, "ventricule", "gauche")
    tool(page, "Surligner").click()
    made = wait_items(page, 1)
    assert (made[0]["kind"], made[0]["tone"], made[0]["excerpt"]) == ("highlight", "yellow", "ventricule gauche")
    assert page.evaluate("getSelection().isCollapsed")
    expect(page.locator("#tool-pill")).to_be_hidden()
    pick(page, "contraction", "contraction")
    tool(page, "Raturer").click()
    assert {i["kind"] for i in wait_items(page, 2)} == {"highlight", "strikeout"}
    expect(pane(page).get_by_text("À retenir, page 1")).to_be_visible()
    page.keyboard.press("Control+z")
    wait_items(page, 1)
    page.keyboard.press("Control+y")
    wait_items(page, 2)


@pytest.mark.parametrize("name, tone", [("Jaune", "yellow"), ("Vert", "green"), ("Rose", "pink"), ("Bleu", "blue")])
def test_the_tool_armed_marks_each_passage_at_the_release(page, server, ui, name, tone):
    open_lesson(page, server)
    ui.open_task(page, "Annoter")
    tool(page, "Surligner").click()
    pill = page.locator("#tool-pill")
    expect(pill).to_contain_text("Surligneur")
    pill.get_by_role("button", name=name).click()
    expect(pill.get_by_role("button", name=name)).to_have_attribute("aria-pressed", "true")
    pick(page, "ventricule", "gauche")
    wait_items(page, 1)
    F.wait_layer(page)
    pick(page, "systole", "systole")
    assert [i["tone"] for i in wait_items(page, 2)] == [tone, tone]
    page.keyboard.press("Escape")
    expect(pill).to_be_hidden()
    expect(tool(page, "Surligner")).to_have_attribute("aria-pressed", "false")


def test_two_passages_marked_in_a_row_are_both_kept(page, server):
    open_lesson(page, server)
    page.evaluate("""() => { const b = [...document.querySelectorAll('.sel-w')];
      const d = Editor.selection.data.get(0).words;
      Editor.annoter.mark('highlight', 'green', [{page: 0, boxes: [d[3].slice(0, 5)]}]);
      Editor.annoter.mark('strike', null, [{page: 0, boxes: [d[5].slice(0, 5)]}]); }""")
    wait_items(page, 2)
    assert "Recommencez" not in page.locator("#toast-slot").inner_text()


def test_a_part_of_a_word_is_marked_alone(page, server):
    open_lesson(page, server)
    page.evaluate("""() => { const s = [...document.querySelectorAll('.sel-w')].find(w => w.textContent.startsWith('contraction'));
      getSelection().setBaseAndExtent(s.firstChild, 0, s.firstChild, 7); }""")
    page.keyboard.press("Control+Shift+H")
    it = wait_items(page, 1)[0]
    F.wait_layer(page)
    whole = page.evaluate("Editor.selection.data.get(0).words.find(w => w[5].startsWith('contraction'))[2]")
    assert 0.45 * whole < it["boxes"][0][2] < 0.8 * whole


def test_the_keyboard_alone(page, server):
    open_lesson(page, server)
    page.evaluate("Editor.annoter && document.activeElement.blur()")
    page.keyboard.press("Control+Shift+H")
    expect(page.locator("#tool-pill")).to_be_visible()
    assert chosen(page) == ["Page"]
    page.keyboard.press("ArrowDown")
    page.keyboard.press("ArrowRight")
    page.keyboard.press("Shift+ArrowRight")
    assert chosen(page) == ["ventricule", "gauche"]
    page.keyboard.press("Enter")
    assert wait_items(page, 1)[0]["excerpt"] == "ventricule gauche"
    F.wait_layer(page)
    page.keyboard.press("ArrowRight")   # goes on from the passage marked
    assert chosen(page) == ["gauche"]
    page.keyboard.press("Escape")
    expect(page.locator("#tool-pill")).to_be_hidden()


def test_the_right_click_offers_the_four_colours_by_the_arrows(page, server):
    open_lesson(page, server)
    pick(page, "ventricule", "gauche")
    click_word(page, "ventricule", button="right")
    menu = page.locator("#sel-menu")
    expect(menu).to_be_visible()
    names = menu.get_by_role("menuitem").evaluate_all("l => l.map(b => b.getAttribute('aria-label') || b.textContent)")
    assert names[0] == "Copier" and names[2] == "Surligner en vert\u00a0: Définition", names
    page.keyboard.press("ArrowDown")
    page.keyboard.press("ArrowDown")
    page.keyboard.press("Enter")
    assert wait_items(page, 1)[0]["tone"] == "green"


def test_the_menu_of_a_mark_changes_its_colour_and_takes_it_away(page, server):
    open_lesson(page, server)
    pick(page, "ventricule", "gauche")
    page.keyboard.press("Control+Shift+H")
    wait_items(page, 1)
    F.wait_layer(page)
    menu = page.locator("#sel-menu")
    click_word(page, "ventricule")
    expect(menu).to_be_visible()
    now = menu.get_by_role("menuitem", name="Couleur en jaune")
    expect(now).to_be_focused()
    expect(now).to_have_css("background-color", "rgb(255, 224, 102)")   # not the colour of an entry pointed
    menu.get_by_role("menuitem", name="Couleur en rose").click()
    page.wait_for_function("Editor.annoter.items() && Editor.annoter.items()[0].tone === 'pink'")
    F.wait_layer(page)
    click_word(page, "ventricule")
    menu.get_by_role("menuitem", name="Supprimer le surlignage").click()
    wait_items(page, 0)
    # a second click selects the word, as everywhere: no menu then
    page.keyboard.press("Control+z")
    wait_items(page, 1)
    F.wait_layer(page)
    click_word(page, "ventricule", click_count=2)
    page.wait_for_timeout(500)
    expect(menu).to_be_hidden()
    assert "ventricule" in page.evaluate("String(getSelection())")


def test_the_names_of_the_colours_and_the_author_are_changed(page, server, ui):
    open_lesson(page, server)
    ui.open_task(page, "Annoter")
    pane(page).get_by_text("Couleurs et auteur").click()
    field = pane(page).get_by_label("Vert")
    expect(field).to_have_value("Définition")
    field.fill("Vocabulaire")
    field.press("Tab")
    author = pane(page).get_by_label("Auteur de vos annotations")
    author.fill("Camille")
    author.press("Tab")
    page.evaluate("Editor.annoter.mark('highlight', 'green', [{page: 0, boxes: [Editor.selection.data.get(0).words[3].slice(0, 5)]}])")
    assert wait_items(page, 1)[0]["author"] == "Camille"
    expect(pane(page).get_by_text("Vocabulaire, page 1")).to_be_visible()


# ---- point 3 --------------------------------------------------------------------------------

def test_a_comment_on_a_passage_is_edited_followed_and_deleted(page, server, ui):
    open_lesson(page, server, pages=6)
    ui.open_task(page, "Annoter")
    pick(page, "ventricule", "gauche")
    tool(page, "Nouveau commentaire").click()
    expect(page.get_by_role("dialog")).to_contain_text("Page 1, sur « ventricule gauche »")
    add_comment(page, "Voir le schéma\nde la page 4")
    card = pane(page).locator(".annot-card")
    expect(card).to_have_count(1)
    expect(card).to_contain_text("page 1")
    expect(card).to_contain_text("Voir le schéma")
    expect(pane(page).locator(".ph")).to_contain_text("1 commentaire dans ce document")
    expect(card).to_have_class("annot-card is-on")
    page.evaluate("document.getElementById('viewer').scrollTop = 1e6")
    page.wait_for_function("Editor.state.page >= 3")
    card.locator(".annot-go").click()
    page.wait_for_function("Editor.state.page === 0")
    card.get_by_role("button", name="Modifier le commentaire de la page 1").click()
    box = page.get_by_role("dialog")
    expect(box.get_by_label("Commentaire", exact=True)).to_have_value("Voir le schéma\nde la page 4")
    box.get_by_label("Commentaire", exact=True).fill("Relu")
    box.get_by_role("button", name="Modifier", exact=True).click()
    expect(card).to_contain_text("Relu")
    card.get_by_role("button", name="Supprimer le commentaire de la page 1").click()
    expect(card).to_have_count(0)
    page.keyboard.press("Control+z")
    expect(card).to_have_count(1)


def test_a_comment_on_a_point_and_its_icon_lead_to_each_other(page, server, ui):
    open_lesson(page, server)
    ui.open_task(page, "Annoter")
    tool(page, "Nouveau commentaire").click()
    expect(page.locator("#tool-pill")).to_contain_text("cliquez à l'endroit")
    slot = page.locator('.page-slot[data-page="0"]').bounding_box()
    zoom = page.evaluate("Editor.state.zoom")
    page.mouse.click(slot["x"] + 200 * zoom, slot["y"] + 250 * zoom)
    add_comment(page, "Ici")
    it = wait_items(page, 1)[0]
    assert it["kind"] == "note" and abs((it["rect"][0] + it["rect"][2]) / 2 - 200) < 2 and abs((it["rect"][1] + it["rect"][3]) / 2 - 250) < 2
    page.keyboard.press("Escape")
    ui.open_task(page, "Pages")
    page.locator(".annot-pin").click()
    expect(pane(page)).to_be_visible()
    expect(pane(page).locator(".annot-card .annot-go")).to_be_focused()


def test_the_comments_of_others_are_shown_as_text(page, server, ui):
    doc = pymupdf.open("pdf", foreign_pdf())
    evil = doc[0].add_text_annot((200, 200), "<img src=x onerror=\"window.pwned=1\"><b>gras</b>")
    evil.set_info(title="<script>window.pwned=1</script>")
    evil.update()
    data = doc.tobytes()
    doc.close()
    open_lesson(page, server, data, 2)
    ui.open_task(page, "Annoter")
    expect(pane(page).get_by_text("Vu ailleurs")).to_be_visible()
    expect(pane(page).get_by_text("page 1, réponse")).to_have_count(1)
    expect(pane(page)).to_contain_text("Alice")
    expect(pane(page)).to_contain_text("onerror=\"window.pwned=1\"")
    assert page.locator("#panel-annoter img, #panel-annoter script, #panel-annoter b b").count() == 0
    assert page.evaluate("window.pwned") is None


def test_a_comment_given_up_is_proposed_again(page, server, ui):
    open_lesson(page, server)
    ui.open_task(page, "Annoter")
    pick(page, "systole", "systole")
    tool(page, "Nouveau commentaire").click()
    box = page.get_by_role("dialog")
    box.get_by_role("button", name="Ajouter", exact=True).click()
    expect(box.get_by_role("alert")).to_have_text("Écrivez d'abord le commentaire.")
    box.get_by_label("Commentaire", exact=True).fill("À demi")
    page.keyboard.press("Escape")
    expect(box).to_be_hidden()
    pick(page, "systole", "systole")
    tool(page, "Nouveau commentaire").click()
    expect(box.get_by_label("Commentaire", exact=True)).to_have_value("À demi")


# ---- point 7 --------------------------------------------------------------------------------

def test_a_pdf_that_forbids_annotations_refuses_and_says_so(page, server, ui):
    data = lesson_pdf(encryption=pymupdf.PDF_ENCRYPT_AES_256, owner_pw="proprietaire", user_pw="",
                      permissions=pymupdf.PDF_PERM_PRINT | pymupdf.PDF_PERM_COPY)
    open_lesson(page, server, data)
    ui.open_task(page, "Annoter")
    expect(pane(page).locator(".annot-note")).to_contain_text("interdit de l'annoter")
    pick(page, "systole", "systole")
    tool(page, "Surligner").click()
    expect(page.locator("#toast-slot")).to_contain_text("interdit de l'annoter")
    wait_items(page, 0)
    close_banners(page)


# ---- the finger -----------------------------------------------------------------------------

def test_the_tools_and_the_pane_hold_in_a_narrow_window(page, server, ui):
    page.set_viewport_size({"width": 720, "height": 520})
    open_lesson(page, server)
    ui.open_task(page, "Annoter")
    tool(page, "Surligner").click()
    pill = page.locator("#tool-pill")
    for b in pill.get_by_role("button").all():
        r, p = b.bounding_box(), pill.bounding_box()
        assert r["x"] >= p["x"] - 0.5 and r["x"] + r["width"] <= p["x"] + p["width"] + 0.5
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    rail = page.locator("#rail")
    page.set_viewport_size({"width": 720, "height": 610})
    box = rail.bounding_box()
    for name in ("Convertir", "Options"):
        last = rail.get_by_role("button", name=name, exact=True).bounding_box()
        assert last["y"] + last["height"] <= box["y"] + box["height"], name
    page.set_viewport_size({"width": 640, "height": 480})   # the smallest window: the rail scrolls
    page.mouse.move(rail.bounding_box()["x"] + 20, 200)
    page.mouse.wheel(0, 600)
    page.wait_for_timeout(200)
    last = rail.get_by_role("button", name="Options", exact=True).bounding_box()
    assert last["y"] + last["height"] <= 480


# ---- quick gestures, and what follows a tool ------------------------------------------------

def slow(page, path, ms):
    """Hold the calls to ``path`` in the page: a route that sleeps would hold Playwright too."""
    page.evaluate("""([path, ms]) => { const real = window.fetch; window.fetch = async (url, how) => {
      if (String(url).includes(path)) await new Promise((r) => setTimeout(r, ms)); return real(url, how); }; }""", [path, ms])


def test_a_passage_chosen_before_the_layer_is_read_again_is_marked(page, server, ui):
    open_lesson(page, server)
    ui.open_task(page, "Annoter")
    tool(page, "Surligner").click()
    slow(page, "/api/selection/page/", 2500)
    pick(page, "ventricule", "gauche")
    wait_items(page, 1)
    F.drag_select(page, word(page, "systole"), word(page, "systole"))
    assert [i["excerpt"] for i in wait_items(page, 2)] == ["ventricule gauche", "systole"]


def test_a_comment_opened_while_a_mark_is_written_is_added(page, server, ui):
    open_lesson(page, server)
    ui.open_task(page, "Annoter")
    slow(page, "/api/annoter/highlight", 2500)
    pick(page, "ventricule", "gauche")
    page.keyboard.press("Control+Shift+H")
    F.drag_select(page, word(page, "systole"), word(page, "systole"))
    page.keyboard.press("Control+Shift+M")
    expect(page.get_by_role("dialog")).to_be_visible()
    assert items(page) == []
    add_comment(page, "Pendant ce temps")
    assert {i["excerpt"] for i in wait_items(page, 2)} == {"ventricule gauche", "systole"}


def test_a_gesture_of_the_document_left_is_not_written_in_the_next_one(page, server, ui):
    open_lesson(page, server)
    held = []
    page.route("**/api/annoter/highlight", lambda route: held.append(route))
    page.evaluate("""() => { const d = Editor.selection.data.get(0).words;
      window.two = Promise.all([3, 5].map((n) => Editor.annoter.mark(n === 3 ? 'highlight' : 'strike', null, [{page: 0, boxes: [d[n].slice(0, 5)]}]))); }""")
    page.wait_for_timeout(200)
    with page.expect_file_chooser() as chooser:
        page.get_by_role("button", name="Ouvrir", exact=True).click()
    chooser.value.set_files(files=[{"name": "autre.pdf", "mimeType": "application/pdf", "buffer": lesson_pdf(1, rotation=90)}])
    expect(page.locator("#doc-name")).to_have_text("autre.pdf")
    held[0].continue_()
    assert page.evaluate("window.two") == [False, False]
    F.wait_layer(page)
    assert items(page) == []


def test_the_tool_after_the_highlighter_turns_the_selection_off(page, server, ui):
    open_lesson(page, server)
    ui.open_task(page, "Annoter")
    tool(page, "Surligner").click()
    pill = page.locator("#tool-pill")
    expect(pill).to_have_attribute("data-selects", "1")
    ui.open_task(page, "Ajouter")
    page.locator("#tool-text").click()
    expect(pill).to_be_visible()
    expect(pill).not_to_contain_text("Surligneur")
    assert pill.get_attribute("data-selects") is None

"""Step 07 from the page: tools "Modifier le paragraphe" and "Modifier la ligne", the
shared bar, Valider, Échap, history and save (recipe points 7 to 11, 18, 20, 21, 22)."""

from __future__ import annotations

import pymupdf
from playwright.sync_api import expect

from fixtures import e07_pdfs

BAR = ["Police", "Taille", "Couleur", "Interligne"]
BUTTONS = ["Gras", "Italique", "Souligné", "Aligner à gauche", "Centrer", "Aligner à droite", "Justifier",
           "Valider", "Annuler"]


def open_case(page, ui, name):
    ui.open_bytes(page, f"{name}.pdf", e07_pdfs.CASES[name]["build"]())
    ui.wait_open(page, f"{name}.pdf", 1)
    page.wait_for_function("document.getElementById('page-image').complete")


def analysis(page):
    return page.evaluate("Editor.api('/api/richtext/analyze', {json: {page: Editor.state.page}})")


def at(page, rect, fx=0.5, fy=0.5):
    """Position (in pixels of the page image) of a point of a displayed rectangle."""
    box = page.locator("#page-image").bounding_box()
    width = page.evaluate("Editor.state.doc.pages[Editor.state.page].width")
    s = box["width"] / width
    return {"x": (rect[0] + fx * (rect[2] - rect[0])) * s, "y": (rect[1] + fy * (rect[3] - rect[1])) * s}


def tool(page, name, *, ui):
    button = ui.command(page, name)
    button.click()
    expect(button).to_have_attribute("aria-pressed", "true")
    return button


def zone(page):
    return page.locator(".e07-zone")


def bar(page):
    return page.get_by_role("toolbar", name="Mise en forme du texte")


def open_block(page, b, modifiers=None):
    page.locator("#page-image").click(position=at(page, b["display_rect"]), modifiers=modifiers or [])


def select_all(page):
    zone(page).click()
    page.keyboard.press("Control+a")


def revision(page):
    return page.evaluate("Editor.state.doc.revision")


# ---- point 7: hover frame and kind ----------------------------------------------------------

def test_hover_frames_each_block_with_its_kind(page, ui):
    open_case(page, ui, "rapport")
    a = analysis(page)
    tool(page, "Modifier le paragraphe", ui=ui)
    frame = page.locator(".e07-frame")
    for b, label in zip(a["blocks"], ["Titre 1", "Titre 2", "Paragraphe", "Paragraphe", "Liste"]):
        page.locator("#page-image").hover(position=at(page, b["display_rect"]))
        expect(frame).to_be_visible()
        expect(frame).to_have_attribute("data-kind", label)
        expect(frame.locator("span")).to_have_text(label)
    tool(page, "Modifier la ligne", ui=ui)
    expect(ui.command(page, "Modifier le paragraphe")).to_have_attribute("aria-pressed", "false")
    line = a["blocks"][2]["lines"][1]
    page.locator("#page-image").hover(position=at(page, line["display_rect"]))
    expect(frame.locator("span")).to_have_text("Ligne")
    fb = frame.bounding_box()
    box = page.locator("#page-image").bounding_box()
    top = at(page, line["display_rect"], 0, 0)["y"] + box["y"]
    assert abs(fb["y"] - top) < 6


# ---- points 8 and 9: the zone and the bar ---------------------------------------------------------

def test_click_opens_an_opaque_zone_with_text_formatting_and_the_bar(page, ui):
    open_case(page, ui, "rapport")
    a = analysis(page)
    tool(page, "Modifier le paragraphe", ui=ui)
    mixed = a["blocks"][3]
    open_block(page, mixed)
    z = zone(page)
    expect(z).to_be_visible()
    expect(z).to_have_attribute("contenteditable", "true")
    assert " ".join(z.inner_text().split()) == mixed["text"]
    # opaque (no alpha), so the text drawn under the zone stays hidden; step 09 takes the colour
    # of the mock-up, the amber wash laid over the white page (--doc-edit-bg of app.css)
    assert z.evaluate("e => getComputedStyle(e).backgroundColor") == "rgb(252, 244, 232)"
    scale = page.evaluate("document.getElementById('page-image').getBoundingClientRect().width / "
                          "Editor.state.doc.pages[0].width")
    first = z.locator(".e07-span").first
    assert "Times" in first.evaluate("e => getComputedStyle(e).fontFamily")
    assert abs(float(first.evaluate("e => getComputedStyle(e).fontSize")[:-2]) - 11 * scale) < 0.2
    bold = z.locator(".e07-span", has_text="un passage gras")
    assert bold.evaluate("e => getComputedStyle(e).fontWeight") == "700"
    italic = z.locator(".e07-span", has_text="passage italique")
    assert italic.evaluate("e => getComputedStyle(e).fontStyle") == "italic"
    red = z.locator(".e07-span", has_text="passage rouge")
    assert red.evaluate("e => getComputedStyle(e).color") == "rgb(204, 26, 26)"
    toolbar = bar(page)
    for label in BAR:
        expect(toolbar.get_by_label(label)).to_be_visible()
    for name in BUTTONS:
        expect(toolbar.get_by_role("button", name=name, exact=True)).to_be_visible()
    options = toolbar.get_by_label("Police").locator("option").all_inner_texts()
    page_fonts = [f["name"] for f in a["fonts"]]
    assert options[:len(page_fonts)] == page_fonts
    assert options[len(page_fonts):len(page_fonts) + 3] == ["Helvetica", "Times", "Courier"]
    expect(toolbar.get_by_label("Police")).to_have_value("page:TimesNewRomanPSMT")
    expect(toolbar.get_by_label("Taille")).to_have_value("11")
    expect(toolbar.get_by_role("button", name="Aligner à gauche")).to_have_attribute("aria-pressed", "true")
    expect(toolbar.get_by_label("Interligne")).to_have_value("1.2")
    # the caret in the bold passage shows Gras pressed
    bold.click()
    expect(toolbar.get_by_role("button", name="Gras")).to_have_attribute("aria-pressed", "true")
    z.locator(".e07-span").first.click()
    expect(toolbar.get_by_role("button", name="Gras")).to_have_attribute("aria-pressed", "false")


def test_click_outside_any_block_says_so_in_french(page, ui):
    open_case(page, ui, "rapport")
    tool(page, "Modifier le paragraphe", ui=ui)
    page.locator("#page-image").click(position=at(page, [450, 700, 500, 750]))
    expect(page.locator(".message.error").last).to_have_text(
        "Cliquez sur un paragraphe, un titre ou un élément de liste.")
    expect(zone(page)).to_have_count(0)


# ---- point 10: Valider, Ctrl+Entrée, Échap, Annuler ----------------------------------------------

def test_escape_and_cancel_write_nothing(page, ui):
    open_case(page, ui, "rapport")
    a = analysis(page)
    rev = revision(page)
    tool(page, "Modifier le paragraphe", ui=ui)
    calls = []
    page.on("request", lambda r: calls.append(r.url) if "/api/richtext/write" in r.url else None)
    open_block(page, a["blocks"][2])
    select_all(page)
    page.keyboard.type("Autre chose")
    page.keyboard.press("Escape")
    expect(zone(page)).to_have_count(0)
    open_block(page, a["blocks"][2])
    bar(page).get_by_role("button", name="Annuler").click()
    expect(zone(page)).to_have_count(0)
    assert revision(page) == rev and not calls
    expect(page.locator("#doc-modified")).to_be_hidden()


def test_valider_writes_with_the_formatting_of_the_bar(page, ui, tmp_path):
    open_case(page, ui, "rapport")
    a = analysis(page)
    rev = revision(page)
    tool(page, "Modifier le paragraphe", ui=ui)
    open_block(page, a["blocks"][2])
    select_all(page)
    page.keyboard.type("Un nouveau ")
    page.keyboard.press("Control+b")
    page.keyboard.type("mot")
    page.keyboard.press("Control+b")
    page.keyboard.type(" puis la suite.")
    # the word "mot" typed in bold: the passages keep it
    bar(page).get_by_role("button", name="Centrer").click()
    page.keyboard.press("Control+Enter")
    expect(zone(page)).to_have_count(0)
    expect(page.locator(".message.success").last).to_have_text("Paragraphe modifié.")
    expect(page.locator("#doc-modified")).to_be_visible()
    assert revision(page) != rev
    b = analysis(page)["blocks"][2]
    assert b["text"] == "Un nouveau mot puis la suite."
    assert [(s["text"].strip(), s["bold"]) for s in b["spans"]] == [
        ("Un nouveau", False), ("mot", True), ("puis la suite.", False)]
    # Ctrl+Z, Ctrl+Y and Enregistrer sous (points 20, 21)
    assert page.evaluate("Editor.state.doc.undo_label") == "Modification du paragraphe"
    page.locator("#page-image").click(position={"x": 2, "y": 2})
    off = ui.command(page, "Modifier le paragraphe")
    off.click()  # turn it off
    expect(off).to_have_attribute("aria-pressed", "false")
    page.keyboard.press("Control+z")
    page.wait_for_function("Editor.state.doc.can_redo")
    assert analysis(page)["blocks"][2]["text"] == a["blocks"][2]["text"]
    page.keyboard.press("Control+y")
    page.wait_for_function("!Editor.state.doc.can_redo")
    assert analysis(page)["blocks"][2]["text"] == "Un nouveau mot puis la suite."
    target = tmp_path / "modifie.pdf"
    page.locator("#btn-save-menu").click()
    page.get_by_role("menuitem", name="Enregistrer sous").click()
    page.get_by_label("Chemin du fichier").fill(str(target))
    page.get_by_role("dialog", name="Enregistrer sous").get_by_role("button", name="Valider").click()
    expect(page.locator(".message.success").last).to_contain_text("Document enregistré")
    doc = pymupdf.open(target)
    text = " ".join(doc[0].get_text().replace("\xa0", " ").split())
    assert "Un nouveau mot puis la suite." in text and "croissance régulière" not in text


def test_line_mode_and_its_history_label(page, ui):
    open_case(page, ui, "rapport")
    a = analysis(page)
    tool(page, "Modifier la ligne", ui=ui)
    line = a["blocks"][2]["lines"][1]
    page.locator("#page-image").click(position=at(page, line["display_rect"]))
    z = zone(page)
    assert " ".join(z.inner_text().split()) == line["text"]
    select_all(page)
    page.keyboard.type("seule ligne changée")
    bar(page).get_by_role("button", name="Valider").click()
    expect(page.locator(".message.success").last).to_have_text("Ligne modifiée.")
    assert page.evaluate("Editor.state.doc.undo_label") == "Modification de la ligne"
    lines = [ln["text"] for ln in analysis(page)["blocks"][2]["lines"]]
    assert lines == [e07_pdfs.PARA1[0], "seule ligne changée", e07_pdfs.PARA1[2]]


def test_shift_click_adds_the_next_block_of_the_column(page, ui):
    open_case(page, ui, "colonnes")
    a = analysis(page)
    tool(page, "Modifier le paragraphe", ui=ui)
    open_block(page, a["blocks"][0])
    open_block(page, a["blocks"][1], modifiers=["Shift"])
    text = " ".join(zone(page).inner_text().split())
    assert text == a["blocks"][0]["text"] + " " + a["blocks"][1]["text"]
    open_block(page, a["blocks"][2], modifiers=["Shift"])
    expect(page.locator(".message.error").last).to_have_text("Maj+clic ajoute un bloc de la même colonne seulement.")


# ---- point 18: rotated page -----------------------------------------------------------------------

def test_rotated_page_zone_on_the_displayed_block(page, ui):
    open_case(page, ui, "tournee")
    a = analysis(page)
    tool(page, "Modifier le paragraphe", ui=ui)
    b = a["blocks"][1]
    open_block(page, b)
    zb = zone(page).bounding_box()
    img = page.locator("#page-image").bounding_box()
    tl = at(page, b["display_rect"], 0, 0)
    assert abs(zb["x"] - (img["x"] + tl["x"])) < 6 and abs(zb["y"] - (img["y"] + tl["y"])) < 6
    assert zb["width"] > zb["height"]
    select_all(page)
    page.keyboard.type("Texte neuf à l'endroit.")
    page.keyboard.press("Control+Enter")
    expect(page.locator(".message.success").last).to_have_text("Paragraphe modifié.")
    assert analysis(page)["blocks"][1]["text"] == "Texte neuf à l'endroit."


# ---- point 19, 22: refusals in French -----------------------------------------------------------

def test_scan_block_points_to_corriger_le_scan(page, ui):
    # step 35, point 2 of its recipe: the click on a scan no longer refuses; it asks whether to make
    # the text editable, or to use « Corriger le scan » for one word; closed, nothing opens
    open_case(page, ui, "scan")
    a = analysis(page)
    tool(page, "Modifier le paragraphe", ui=ui)
    open_block(page, a["blocks"][0])
    ask = page.locator("#scanedit-propose")
    expect(ask).to_contain_text("Cette page est un scan. Rendre son texte modifiable\u00a0?")
    expect(ask.get_by_role("button", name="Corriger le scan")).to_be_visible()
    expect(ask.get_by_role("button", name="Rendre le texte modifiable")).to_be_visible()
    ask.get_by_role("button", name="Fermer").last.click()
    expect(ask).to_be_hidden()
    expect(zone(page)).to_have_count(0)


def test_every_error_of_the_api_has_a_french_message(page, ui):
    open_case(page, ui, "rapport")
    out = page.evaluate("""async () => {
        const r = [];
        for (const body of [{page: 'x'}, {page: 0, revision: -1, lines: [[0,0,1,1]], passages: []}]) {
            try { await Editor.api('/api/richtext/write', {json: body}); } catch (e) { r.push(e.code); }
        }
        return [r, [...document.querySelectorAll('.message.error')].map(m => m.textContent)];
    }""")
    codes, messages = out
    assert codes == ["richtext_bad_request", "richtext_stale"]
    assert "Cette modification n'a pas abouti. Réessayez." in messages
    assert "Le document a changé depuis le choix du bloc\u00a0: choisissez-le de nouveau." in messages


def test_too_long_text_refused_with_a_message_and_no_change(page, ui):
    open_case(page, ui, "rapport")
    a = analysis(page)
    rev = revision(page)
    tool(page, "Modifier le paragraphe", ui=ui)
    open_block(page, a["blocks"][7])
    select_all(page)
    page.keyboard.insert_text((a["blocks"][7]["text"] + " ") * 8)
    page.keyboard.press("Control+Enter")
    expect(page.locator(".message.error").last).to_have_text(
        "Le texte ne tient pas dans la place disponible, même réduit de moitié\u00a0: raccourcissez-le.")
    expect(zone(page)).to_be_visible()
    assert revision(page) == rev


def test_font_substitution_and_reduction_are_reported(page, ui):
    open_case(page, ui, "partielle")
    a = analysis(page)
    tool(page, "Modifier le paragraphe", ui=ui)
    open_block(page, a["blocks"][0])
    select_all(page)
    page.keyboard.press("Control+b")
    page.keyboard.type("Texte gras")
    page.keyboard.press("Control+Enter")
    expect(page.locator(".message.warning").last).to_have_text(
        "La police « Arial Regular » n'a pas toutes ces lettres ou cette variante\u00a0: « Arial gras » de Windows la remplace.")


# ---- point 11: the bar of « Ajouter du texte » -------------------------------------------------------

def test_text_tool_uses_the_shared_bar_and_writes_bold_centred_text(page, ui):
    open_case(page, ui, "rapport")
    ui.command(page, "Texte").click()
    page.locator("#page-image").click(position=at(page, [100, 600, 101, 601]))
    expect(page.get_by_role("group", name="Bloc de texte")).to_be_visible()
    # step 09 (recette point 9): the shared bar of the block is in the panel, « Mise en forme »
    block = bar(page)
    for label in ("Police", "Taille", "Couleur", "Interligne"):
        expect(block.get_by_label(label)).to_be_visible()
    for name in ("Gras", "Italique", "Souligné", "Centrer", "Valider", "Annuler"):
        expect(block.get_by_role("button", name=name, exact=True)).to_be_visible()
    page.get_by_label("Texte à ajouter").fill("Ajout en gras")
    block.get_by_role("button", name="Gras").click()
    # step 27: the field of a case is rich, the weight is the one of its letters (each passage)
    letters = page.get_by_label("Texte à ajouter").locator(".e07-span")
    expect(letters).to_have_count(1)
    expect(letters).to_have_css("font-weight", "700")
    block.get_by_role("button", name="Valider").click()
    expect(page.locator(".message.success").last).to_have_text("Texte ajouté.")
    assert page.evaluate("Editor.state.doc.undo_label") == "Ajout de texte"
    spans = page.evaluate("""async () => (await Editor.api('/api/richtext/analyze', {json: {page: 0}}))
        .blocks.flatMap(b => b.spans).filter(s => s.text.includes('Ajout en gras'))""")
    assert spans and spans[0]["bold"] and spans[0]["font"] == "Helvetica-Bold"

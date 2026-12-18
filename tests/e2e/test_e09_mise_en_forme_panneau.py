"""Step 09, recette points 4, 8 and 9 in Chromium (lot B1).

Point 9: the formatting of an edited block (Modifier le paragraphe, Modifier la
ligne, Texte) lives in the panel, title « Mise en forme »: every control of the
bar (Police, Taille, Couleur, Gras... Interligne, then Annuler and Valider in the
footer) is inside the panel, none outside it, none over the page; the block keeps
its frame. Leaving it (Annuler, Échap, Valider) gives the panel back the task it
showed, and at 1024 px a closed panel opens for the formatting and closes again.
Point 8: a tool waiting for a gesture on the page shows the pill at the top of the
page with its name and « Quitter »; « Quitter » and Échap leave the tool.
Point 4: in Corriger, a chosen word turns the panel into « Corriger le texte »,
with a back button « Corriger » that gives the list back.
"""

from __future__ import annotations

from playwright.sync_api import expect

from fixtures import e03_pdfs, e04_pdfs, e07_pdfs
from test_e04_selection import activate, click_word, open_pdf
from volet_droit import toggle_panel

CONTROLS = ["Police", "Taille", "Couleur", "Interligne"]
BUTTONS = ["Gras", "Italique", "Souligné", "Aligner à gauche", "Centrer", "Aligner à droite", "Justifier",
           "Annuler", "Valider"]

# Every visible element of the formatting (controls of the toolbar, its buttons): its
# rectangle, and whether it lies inside the panel #side.
FORMAT_BOXES = """() => {
  const side = document.getElementById('side');
  const bars = [...document.querySelectorAll('[role=toolbar][aria-label="Mise en forme du texte"]')];
  const items = bars.flatMap((b) => [...b.querySelectorAll('button, input, select, label')]);
  return {bars: bars.length, items: items.filter((e) => e.getClientRects().length).map((e) => {
    const r = e.getBoundingClientRect();
    return {name: e.getAttribute('aria-label') || e.textContent.trim().slice(0, 20), inside: side.contains(e),
            x0: r.left, y0: r.top, x1: r.right, y1: r.bottom};
  })};
}"""


def _rect(locator):
    b = locator.bounding_box()
    return b["x"], b["y"], b["x"] + b["width"], b["y"] + b["height"]


def _cuts(a, b):
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def _check_formatting_in_panel(page, block):
    """The formatting is the view « Mise en forme » of the panel, nothing of it over `block` or the page."""
    side = page.locator("#side")
    expect(side.locator("#panel-slot")).to_be_visible()
    expect(side.locator("#panel-slot h2")).to_have_text("Mise en forme")
    bar = side.get_by_role("toolbar", name="Mise en forme du texte")
    expect(bar).to_be_visible()
    for name in CONTROLS:
        expect(bar.get_by_label(name)).to_be_visible()
    for name in BUTTONS:
        expect(bar.get_by_role("button", name=name, exact=True)).to_be_visible()
    expect(bar).to_contain_text("Ctrl+Entrée")
    boxes = page.evaluate(FORMAT_BOXES)
    assert boxes["bars"] == 1, boxes
    outside = [i["name"] for i in boxes["items"] if not i["inside"]]
    assert not outside, f"controls of the formatting outside the panel: {outside}"
    zone = _rect(block)
    viewer = _rect(page.locator("#viewer"))
    over = [i["name"] for i in boxes["items"] if _cuts((i["x0"], i["y0"], i["x1"], i["y1"]), zone)
            or _cuts((i["x0"], i["y0"], i["x1"], i["y1"]), viewer)]
    assert not over, f"controls of the formatting over the page: {over}"
    expect(block).to_be_visible()


def _rail(page, name):
    return page.get_by_role("navigation", name="Tâches").get_by_role("button", name=name, exact=True)


def _pill(page):
    return page.locator("#tool-pill")


def _block_point(page, rect):
    box = page.locator("#page-image").bounding_box()
    width = page.evaluate("Editor.state.doc.pages[Editor.state.page].width")
    s = box["width"] / width
    return {"x": (rect[0] + rect[2]) / 2 * s, "y": (rect[1] + rect[3]) / 2 * s}


def _open_report(page, ui):
    ui.open_bytes(page, "rapport.pdf", e07_pdfs.CASES["rapport"]["build"]())
    ui.wait_open(page, "rapport.pdf", 1)
    page.wait_for_function("document.getElementById('page-image').complete")
    return page.evaluate("Editor.api('/api/richtext/analyze', {json: {page: Editor.state.page}})")


def test_paragraph_formatting_is_in_the_panel_at_100_and_200_percent_top_and_bottom(page, ui):
    a = _open_report(page, ui)
    tool = ui.command(page, "Modifier le paragraphe")
    tool.click()
    expect(tool).to_have_attribute("aria-pressed", "true")
    for zoom in ("100 %", "200 %"):
        while page.locator("#zoom-factor").inner_text() != zoom:
            page.locator("#btn-zoom-in").click()
        page.wait_for_function("document.getElementById('page-image').complete")
        for b in (a["blocks"][0], a["blocks"][-1]):
            point = _block_point(page, b["display_rect"])
            page.locator("#page-image").scroll_into_view_if_needed()
            page.locator("#page-image").click(position=point)
            zone = page.locator(".e07-zone")
            expect(zone).to_be_visible()
            zone.scroll_into_view_if_needed()
            _check_formatting_in_panel(page, zone)
            page.locator("#side").get_by_role("button", name="Annuler", exact=True).click()
            expect(zone).to_have_count(0)
            expect(page.locator("#panel-slot")).to_be_hidden()
            expect(page.locator("#task-view")).to_be_visible()
            expect(_rail(page, "Corriger")).to_have_attribute("aria-pressed", "true")


def test_escape_and_valider_give_the_task_back_and_the_values_are_written(page, ui):
    a = _open_report(page, ui)
    ui.command(page, "Modifier la ligne").click()
    line = a["blocks"][2]["lines"][0]
    page.locator("#page-image").click(position=_block_point(page, line["display_rect"]))
    zone = page.locator(".e07-zone")
    expect(zone).to_be_visible()
    expect(page.locator("#panel-slot .ph p")).to_contain_text("Ligne, page 1")
    _check_formatting_in_panel(page, zone)
    side = page.locator("#side")
    size = side.get_by_label("Taille", exact=True)
    before = float(size.input_value())
    side.get_by_role("button", name="Augmenter de 0,5 point", exact=True).click()
    assert float(size.input_value()) > before
    side.get_by_role("button", name="Réduire de 0,5 point", exact=True).click()
    lh = side.get_by_label("Interligne", exact=True)
    lh_before = float(lh.input_value())
    side.get_by_role("button", name="Espacer les lignes", exact=True).click()
    assert abs(float(lh.input_value()) - lh_before - 0.05) < 1e-6
    side.get_by_label("Couleur", exact=True).fill("#ff0000")
    expect(side.locator(".dd span")).to_have_text("#FF0000")
    expect(page.locator("#panel-slot .tip")).to_have_text(
        "Si le texte s'allonge, le bloc descend sur la zone vide en dessous. Sinon, le texte est réduit et un message vous le signale.")
    tag = page.locator(".e07-tag")
    expect(tag).to_have_text("Ligne")
    zone.press("Escape")
    expect(zone).to_have_count(0)
    expect(tag).to_have_count(0)
    expect(page.locator("#task-view")).to_be_visible()
    # the tool is still on: Échap closed the zone only; the zone again, Gras then Valider
    page.locator("#page-image").click(position=_block_point(page, line["display_rect"]))
    expect(zone).to_be_visible()
    zone.click()
    page.keyboard.press("Control+a")
    page.locator("#side").get_by_role("button", name="Gras", exact=True).click()
    page.locator("#side").get_by_role("button", name="Valider", exact=True).click()
    expect(zone).to_have_count(0)
    expect(page.locator("#doc-modified")).to_be_visible()
    expect(page.locator("#task-view")).to_be_visible()
    expect(_rail(page, "Corriger")).to_have_attribute("aria-pressed", "true")
    after = page.evaluate("Editor.api('/api/richtext/analyze', {json: {page: Editor.state.page}})")
    spans = [s for ln in after["blocks"][2]["lines"][:1] for s in ln["spans"] if s["text"].strip()]
    assert spans and all(s["bold"] for s in spans), spans


def _no_click_message(page):
    """The pill says what to do: no message « Cliquez sur ... » repeats it (B1 suite, point 5)."""
    page.wait_for_timeout(600)
    # step 11: the lines of the box and the bubble of the page
    expect(page.locator("#messages .message, #toast-slot .toast", has_text="Cliquez sur")).to_have_count(0)


def test_pill_of_the_mode_quitter_and_escape_leave_the_tool(page, ui):
    _open_report(page, ui)
    tool = ui.command(page, "Modifier le paragraphe")
    tool.click()
    pill = _pill(page)
    expect(pill).to_be_visible()
    expect(pill).to_contain_text("Modifier le paragraphe")
    _no_click_message(page)
    pill.get_by_role("button", name="Quitter", exact=True).click()
    expect(tool).to_have_attribute("aria-pressed", "false")
    expect(pill).to_be_hidden()
    expect(page.locator(".e07-layer")).to_be_hidden()
    tool = ui.command(page, "Modifier la ligne")
    tool.click()
    expect(pill).to_contain_text("Modifier la ligne")
    _no_click_message(page)
    page.keyboard.press("Escape")
    expect(tool).to_have_attribute("aria-pressed", "false")
    expect(pill).to_be_hidden()


def test_text_tool_pill_then_its_formatting_in_the_panel_and_back_to_ajouter(page, ui):
    ui.open_bytes(page, "texte.pdf", e03_pdfs.pages_pdf())
    ui.wait_open(page, "texte.pdf", 3)
    texte = ui.command(page, "Texte")
    texte.click()
    pill = _pill(page)
    expect(pill).to_be_visible()
    expect(pill).to_contain_text("Texte")
    _no_click_message(page)
    pill.get_by_role("button", name="Quitter", exact=True).click()
    expect(texte).to_have_attribute("aria-pressed", "false")
    texte.click()
    page.keyboard.press("Escape")
    expect(texte).to_have_attribute("aria-pressed", "false")
    expect(pill).to_be_hidden()
    texte.click()
    box = page.locator("#page-image").bounding_box()
    page.mouse.click(box["x"] + box["width"] * 0.25, box["y"] + box["height"] * 0.3)
    block = page.locator(".e03-text")
    expect(block).to_be_visible()
    # Step 21 (recette 21, point 1): « Texte » stays armed after a case is laid, so that each
    # further click lays another case; its pill stays.
    expect(pill).to_be_visible()
    expect(block.get_by_label("Police")).to_have_count(0)
    _check_formatting_in_panel(page, block)
    page.get_by_label("Texte à ajouter").fill("Bonjour")
    page.locator("#side").get_by_role("button", name="Valider", exact=True).click()
    expect(block).to_have_count(0)
    expect(page.locator("#doc-modified")).to_be_visible()
    expect(page.locator("#task-view")).to_be_visible()
    expect(_rail(page, "Ajouter")).to_have_attribute("aria-pressed", "true")


def test_at_1024_a_closed_panel_opens_for_the_formatting_and_closes_after(page, ui):
    page.set_viewport_size({"width": 1024, "height": 720})
    a = _open_report(page, ui)
    ui.command(page, "Modifier le paragraphe").click()
    toggle_panel(page)
    expect(page.locator("#app-frame")).to_have_attribute("data-volet", "ferme")
    page.locator("#page-image").click(position=_block_point(page, a["blocks"][2]["display_rect"]))
    zone = page.locator(".e07-zone")
    expect(zone).to_be_visible()
    expect(page.locator("#app-frame")).to_have_attribute("data-volet", "ouvert")
    _check_formatting_in_panel(page, zone)
    zone.press("Escape")
    expect(page.locator("#app-frame")).to_have_attribute("data-volet", "ferme")


def test_chosen_word_turns_the_panel_into_corriger_le_texte_with_a_back_button(page, ui):
    data = e04_pdfs.base14_pdf()
    open_pdf(page, ui, "b.pdf", data)
    tool = activate(page, ui=ui)
    pill = _pill(page)
    expect(pill).to_contain_text("Corriger le texte")
    click_word(page, data, "Facture")
    slot = page.locator("#panel-slot")
    expect(slot).to_be_visible()
    expect(slot.locator("h2").first).to_have_text("Corriger le texte")
    expect(slot).to_contain_text("Mot choisi, page 1")
    expect(page.locator("#task-view")).to_be_hidden()
    expect(slot.get_by_label("Nouveau texte")).to_have_value("Facture")
    expect(slot.get_by_role("button", name="Remplacer", exact=True)).to_be_visible()
    expect(slot.locator(".tip")).to_have_text(
        "Le nouveau texte garde la police d'origine si elle a toutes ses lettres."
        " Sinon, une police de remplacement est prise et un message vous le signale.")
    back = slot.get_by_role("button", name="Retour à Corriger")
    expect(back).to_contain_text("Corriger")
    back.click()
    expect(slot).to_be_hidden()
    expect(page.locator("#task-view")).to_be_visible()
    expect(page.locator("#panel-textedit")).to_be_hidden()
    expect(tool).to_have_attribute("aria-pressed", "true")
    # Échap: first the chosen word, then the tool
    click_word(page, data, "Facture")
    expect(slot).to_be_visible()
    page.locator("#page-image").focus()
    page.keyboard.press("Escape")
    expect(slot).to_be_hidden()
    expect(tool).to_have_attribute("aria-pressed", "true")
    page.keyboard.press("Escape")
    expect(tool).to_have_attribute("aria-pressed", "false")
    expect(pill).to_be_hidden()

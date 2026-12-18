"""Step 21 from the page: several cases of « Texte », orange while open, blue once validated
(recette 21, points 1 to 7 and 14).

The page is driven as a user does: « Texte » armed, clicks on the page, typing, the panel of the
formatting, « Valider » and Ctrl+Entrée, a click on a blue text, the thumbnails, the rail, then
« Enregistrer sous » and the saved file read back by PyMuPDF. The colours of the frames are read in
the DOM (getComputedStyle), their places against the rectangles of /api/textlayer/list.
"""

from __future__ import annotations

import pymupdf
from playwright.sync_api import expect

import test_e19_texte_reeditable as T
from fixtures import e03_pdfs

CASE = ".e21-case"
FRAME = ".e21-frame"
DIALOG = "#input-dialog"
ORANGE = "rgb(232, 89, 12)"
BLUE = "rgb(31, 95, 214)"


def confirms(page):
    """The native questions (window.confirm) asked, each one accepted unless told otherwise."""
    state = {"asked": [], "accept": True}

    def answer(d):
        state["asked"].append(d.message)
        d.accept() if state["accept"] else d.dismiss()

    page.on("dialog", answer)
    return state


def arm(page, ui):
    button = ui.command(page, "Texte")
    button.click()
    expect(button).to_have_attribute("aria-pressed", "true")


def lay(page, fx, fy, text):
    """With « Texte » armed: a click on the current page lays a new case, `text` typed in it."""
    before = page.locator(CASE).count()
    T._click_at(page, fx, fy)
    expect(page.locator(CASE)).to_have_count(before + 1)
    serial = page.locator(CASE).nth(before).get_attribute("data-case")
    area = page.locator(f'{CASE}[data-case="{serial}"]').get_by_label(T.AREA)
    expect(area).to_be_focused()
    area.press_sequentially(text)
    expect(area).to_have_js_property("value", text)
    return area


def shown_cases(page):
    """The values of the cases shown now, in their order in the page."""
    return page.evaluate("""() => [...document.querySelectorAll('.e21-case')]
        .filter((c) => !c.hidden && c.getClientRects().length).map((c) => c.querySelector('.e27-input').value)""")


def fmt(page):
    return page.locator(T.FORMAT)


def frame_of(page, obj):
    return page.locator(f'{FRAME}[data-id="{obj["id"]}"]')


def frame_matches(page, obj):
    """The blue frame of `obj` lies on its text, within 2 pixels."""
    frame = frame_of(page, obj)
    expect(frame).to_be_visible()
    want = T._shown_box(page, obj)
    got = frame.bounding_box()
    got = (got["x"], got["y"], got["x"] + got["width"], got["y"] + got["height"])
    assert all(abs(a - b) <= 2 for a, b in zip(want, got)), (want, got)


def outline(locator):
    return locator.evaluate("(e) => getComputedStyle(e).outlineColor")


def editable(page):
    return [o for o in T._objects(page) if o["editable"]]


def test_several_cases_keep_their_page_text_and_formatting_and_valider_one(page, ui, tmp_path):
    asked = confirms(page)
    T._open(page, ui)
    arm(page, ui)
    alpha = lay(page, 0.2, 0.2, "Alpha")
    fmt(page).get_by_label("Taille").fill("20")
    beta = lay(page, 0.4, 0.6, "Beta")
    fmt(page).get_by_role("button", name="Gras").click()
    # the tool stays armed, the first case kept with its text and its size
    expect(ui.command(page, "Texte")).to_have_attribute("aria-pressed", "true")
    assert shown_cases(page) == ["Alpha", "Beta"]
    # another page by its thumbnail: no question, the cases stay on page 1
    T._go(page, 1)
    expect(page.locator(DIALOG)).to_be_hidden()
    assert shown_cases(page) == []
    gamma = lay(page, 0.3, 0.3, "Gamma")
    fmt(page).get_by_label("Taille").fill("30")
    T._go(page, 0)
    assert shown_cases(page) == ["Alpha", "Beta"]
    expect(gamma).to_be_hidden()
    # the panel shows the formatting of the case pressed; a change touches that case only
    alpha.click()
    expect(fmt(page).get_by_label("Taille")).to_have_value("20")
    expect(fmt(page).get_by_role("button", name="Gras")).to_have_attribute("aria-pressed", "false")
    beta.click()
    expect(fmt(page).get_by_label("Taille")).to_have_value("12")
    expect(fmt(page).get_by_role("button", name="Gras")).to_have_attribute("aria-pressed", "true")
    # step 27: the weight is the one of the letters of the field, every passage of them
    weights = "(a) => [...new Set([...a.querySelectorAll('.e07-span')].map((s) => getComputedStyle(s).fontWeight))].join()"
    assert alpha.evaluate(weights) in ("400", "normal")
    assert beta.evaluate(weights) in ("700", "bold")
    # the orange frame of a case
    assert outline(page.locator(CASE).first) == ORANGE
    page.screenshot(path=str(T._captures(tmp_path) / "e21-cases-orange.png"))
    # Ctrl+Entrée in Beta validates Beta alone: it becomes a blue text, the others stay
    beta.press("Control+Enter")
    expect(page.locator(".message.success").last).to_have_text("Texte ajouté.")
    expect(page.locator(CASE)).to_have_count(2)
    assert shown_cases(page) == ["Alpha"]
    texts = [(o["page"], o["settings"]["text"], o["settings"]["bold"], o["settings"]["size"]) for o in editable(page)]
    assert texts == [(0, "Beta", True, 12)], texts
    obj = T._one(page, "Beta")
    frame_matches(page, obj)
    assert outline(frame_of(page, obj)) == BLUE
    assert ORANGE != BLUE
    page.screenshot(path=str(T._captures(tmp_path) / "e21-orange-et-bleu.png"))
    # « Valider » of the panel validates the active case alone (Alpha), Gamma stays on page 2
    alpha.click()
    fmt(page).get_by_role("button", name="Valider", exact=True).click()
    expect(page.locator(CASE)).to_have_count(1)
    T._go(page, 1)
    assert shown_cases(page) == ["Gamma"]
    expect(fmt(page)).to_have_count(0)
    page.locator(CASE).first.get_by_label(T.AREA).click()
    expect(fmt(page).get_by_label("Taille")).to_have_value("30")
    assert sorted(o["settings"]["text"] for o in editable(page)) == ["Alpha", "Beta"]
    assert asked["asked"] == []


def test_a_click_on_a_blue_text_reopens_it_the_others_stay(page, ui):
    asked = confirms(page)
    T._open(page, ui)
    T._add(page, ui, "Bleu un", 0.2, 0.2)
    T._add(page, ui, "Bleu deux", 0.2, 0.6)
    one, two = T._one(page, "Bleu un"), T._one(page, "Bleu deux")
    arm(page, ui)
    lay(page, 0.6, 0.4, "Orange")
    frame_matches(page, one)
    frame_matches(page, two)
    # a click on « Bleu un » reopens it, filled with its content and settings, its old drawing covered
    page.mouse.click(*T._centre(page, one))
    expect(page.locator(CASE)).to_have_count(2)
    assert sorted(shown_cases(page)) == ["Bleu un", "Orange"]
    expect(fmt(page).get_by_label("Taille")).to_have_value("24")
    expect(frame_of(page, one)).to_have_count(0)
    frame_matches(page, two)
    expect(page.locator(".e19-cover")).to_have_count(1)
    expect(page.locator(".e19-cover")).to_be_visible()
    # Échap in the reopened case closes it alone: the text is back blue, the orange case stays
    reopened = page.locator(f"{CASE}.e19-editing")
    reopened.get_by_label(T.AREA).press("Escape")
    expect(reopened).to_have_count(0)
    expect(page.locator(".e19-cover")).to_have_count(0)
    assert shown_cases(page) == ["Orange"]
    frame_matches(page, one)
    # the tool not armed (Quitter of its pill): a click on a blue text still reopens it
    page.locator("#tool-pill").get_by_role("button", name="Quitter").click()
    expect(ui.command(page, "Texte")).to_have_attribute("aria-pressed", "false")
    T._hover(page, two)
    page.mouse.click(*T._centre(page, two))
    expect(page.locator(f"{CASE}.e19-editing").get_by_label(T.AREA)).to_have_js_property("value", "Bleu deux")
    assert sorted(shown_cases(page)) == ["Bleu deux", "Orange"]
    assert [o["settings"]["text"] for o in editable(page)] == ["Bleu un", "Bleu deux"]
    assert asked["asked"] == []


def test_frames_and_cases_only_in_ajouter_and_follow_the_zoom_and_the_column(page, ui):
    T._open(page, ui)
    T._add(page, ui, "Sur la page un", 0.2, 0.2)
    T._go(page, 1)
    T._add(page, ui, "Sur la page deux", 0.2, 0.2)
    T._go(page, 0)
    one, two = T._one(page, "Sur la page un"), T._one(page, "Sur la page deux")
    arm(page, ui)
    lay(page, 0.5, 0.5, "En cours")
    frame_matches(page, one)
    # the frame of a reading page of the column is on its text too
    expect(frame_of(page, two)).to_have_count(1)
    slot = page.locator('.page-slot[data-page="1"] > img.page-read')
    slot.scroll_into_view_if_needed()
    page.wait_for_timeout(300)
    box = slot.bounding_box()
    info = page.evaluate("Editor.state.doc.pages[1]")
    r = pymupdf.Rect(two["rect"]) * ~pymupdf.Matrix(*info["derotation"])
    r.normalize()
    s = box["width"] / info["width"]
    want = (box["x"] + r.x0 * s, box["y"] + r.y0 * s, box["x"] + r.x1 * s, box["y"] + r.y1 * s)
    got = frame_of(page, two).bounding_box()
    got = (got["x"], got["y"], got["x"] + got["width"], got["y"] + got["height"])
    assert all(abs(a - b) <= 2 for a, b in zip(want, got)), (want, got)
    T._go(page, 0)
    # the zoom: the frame follows
    page.locator("#btn-zoom-in").click()
    page.wait_for_timeout(400)
    frame_matches(page, one)
    # another task: the cases and the frames are hidden, kept as they were
    page.locator(CASE).first.get_by_label(T.AREA).click()
    fmt(page).get_by_label("Taille").fill("18")
    page.locator("#tool-pill").get_by_role("button", name="Quitter").click()
    ui.open_task(page, "Pages")
    expect(page.locator(CASE)).to_be_hidden()
    assert page.evaluate("[...document.querySelectorAll('.e21-frame')].every((f) => f.hidden)")
    expect(page.locator(DIALOG)).to_be_hidden()
    ui.open_task(page, "Ajouter")
    assert shown_cases(page) == ["En cours"]
    frame_matches(page, one)
    page.locator(CASE).first.get_by_label(T.AREA).click()
    expect(fmt(page).get_by_label("Taille")).to_have_value("18")


def test_nothing_new_in_the_saved_pdf_neither_frame_nor_orange_text(page, ui, tmp_path):
    confirms(page)
    T._open(page, ui)
    T._add(page, ui, "Valide et bleu", 0.2, 0.2)
    arm(page, ui)
    lay(page, 0.5, 0.5, "Jamais dans le fichier")
    frame_matches(page, T._one(page, "Valide et bleu"))
    out = tmp_path / "e21-enregistre.pdf"
    page.locator("#btn-save-menu").click()
    page.get_by_role("menuitem", name="Enregistrer sous").click()
    page.locator(DIALOG).get_by_role("button", name="Non", exact=True).click()
    page.get_by_label("Chemin du fichier").fill(str(out))
    page.get_by_role("dialog", name="Enregistrer sous").get_by_role("button", name="Valider").click()
    expect(page.locator(".message.success").last).to_contain_text("Document enregistré")
    doc = pymupdf.open(out)
    text = "".join(p.get_text() for p in doc)
    assert "Valide et bleu" in text and "Jamais dans le fichier" not in text
    reference = pymupdf.open(stream=e03_pdfs.pages_pdf(), filetype="pdf")
    for got, ref in zip(doc, reference):
        assert len(got.get_drawings()) == len(ref.get_drawings()), got.number
    for p in doc:
        for d in p.get_drawings():
            for colour in (d.get("color"), d.get("fill")):
                assert colour is None or not (abs(colour[2] - 214 / 255) < 0.05 and colour[0] < 0.2), d


def test_another_tool_and_a_new_revision_keep_every_case(page, ui):
    """Point 14: a validation, a rotation of another page or another tool closes no other case."""
    asked = confirms(page)
    T._open(page, ui)
    arm(page, ui)
    lay(page, 0.2, 0.2, "Reste un")
    T._go(page, 1)
    lay(page, 0.2, 0.2, "Reste deux")
    # a rotation of page 3 (menu of the tool, the selection on page 3)
    page.locator('.thumb[data-page="2"]').click()
    ui.click_command(page, "Tourner à droite")
    expect(page.locator(".message.success").last).to_contain_text("Rotation")
    T._go(page, 1)
    ui.open_task(page, "Ajouter")
    assert shown_cases(page) == ["Reste deux"]
    T._go(page, 0)
    assert shown_cases(page) == ["Reste un"]
    # the window Signature opened and closed: the cases stay
    ui.command(page, "Signature").click()
    dialog = page.get_by_role("dialog", name="Signature")
    expect(dialog).to_be_visible()
    page.keyboard.press("Escape")
    expect(dialog).to_be_hidden()
    ui.open_task(page, "Ajouter")
    assert shown_cases(page) == ["Reste un"]
    expect(page.locator(CASE)).to_have_count(2)
    assert asked["asked"] == []

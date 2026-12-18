"""Step 21: the cases of « Texte » follow their page, and the history leaves them open
(recette 21, points 11 to 13).

A rotation turns a case with its page and « Valider » writes the text where the case shows it; a
move of pages (drag of a thumbnail) and an insertion move each case with its page; removing a page
that bears cases asks first; Ctrl+Z and Ctrl+Y in a field undo its typing only; « Annuler » and
« Rétablir » outside a case act on the document without a question, the cases staying on their page.
"""

from __future__ import annotations

import re

import pymupdf
from playwright.sync_api import expect

import test_e19_texte_reeditable as T
import test_e21_cases_multiples as C
from fixtures import e03_pdfs


def doc(page):
    return page.evaluate("Editor.state.doc")


def on_page(page, number):
    """The values of the cases shown on page `number` once it is the current page."""
    T._go(page, number)
    page.wait_for_timeout(150)
    return C.shown_cases(page)


def texts(page):
    return [(o["page"], o["settings"]["text"]) for o in C.editable(page)]


def drag_thumb(page, source, target):
    """Drag the thumbnail of page `source` (0 based) onto the bottom part of the one of `target`."""
    dst = page.locator(f'.thumb[data-page="{target}"]')
    dst.scroll_into_view_if_needed()
    page.wait_for_function("(el) => el.complete && el.naturalHeight > 0", arg=dst.locator("img").element_handle())
    box = dst.bounding_box()
    page.locator(f'.thumb[data-page="{source}"]').drag_to(dst, target_position={"x": box["width"] / 2,
                                                                                 "y": box["height"] - 4})


def anchor_of(page, case):
    """The anchor of the case (its top left corner) in points of the displayed page."""
    return case.evaluate("""(el) => { const img = document.getElementById('page-image');
        const page = Editor.state.doc.pages[Editor.state.page];
        const s = img.getBoundingClientRect().width / page.width;
        return [(parseFloat(el.style.left) - img.offsetLeft) / s, (parseFloat(el.style.top) - img.offsetTop) / s]; }""")


def test_a_rotation_turns_the_case_and_valider_writes_where_it_shows(page, ui):
    asked = C.confirms(page)
    T._open(page, ui)
    assert doc(page)["pages"][0]["rotation"] == 0
    C.arm(page, ui)
    C.lay(page, 0.3, 0.3, "Tourné avec sa page")
    case = page.locator(C.CASE).first
    ux, uy = anchor_of(page, case)  # page 1 is not turned: displayed points are unrotated points
    ui.click_command(page, "Tourner à droite")
    expect(page.locator(".message.success").last).to_contain_text("Rotation à droite")
    info = doc(page)["pages"][0]
    assert info["rotation"] == 90
    shown = pymupdf.Point(ux, uy) * ~pymupdf.Matrix(*info["derotation"])
    x, y = anchor_of(page, case)
    assert abs(x - shown.x) <= 1 and abs(y - shown.y) <= 1, ((x, y), shown)
    assert "rotate(90deg)" in case.evaluate("(el) => el.style.transform")
    expect(case.get_by_label(T.AREA)).to_have_js_property("value", "Tourné avec sa page")
    case.get_by_label(T.AREA).click()
    case.get_by_label(T.AREA).press("Control+Enter")
    expect(page.locator(".message.success").last).to_have_text("Texte ajouté.")
    obj = T._one(page, "Tourné avec sa page")
    s = obj["settings"]
    assert obj["page"] == 0 and s["rotation"] == 0, obj
    assert abs(s["x"] - ux) < 0.5 and abs(s["y"] - uy) < 0.5, (s, ux, uy)
    C.frame_matches(page, obj)
    assert asked["asked"] == []


def test_moved_and_inserted_pages_carry_their_cases_and_the_history_follows(page, ui):
    asked = C.confirms(page)
    T._open(page, ui)
    C.arm(page, ui)
    C.lay(page, 0.2, 0.2, "Sur un")
    T._go(page, 2)
    C.lay(page, 0.3, 0.3, "Sur trois")
    # page 1 dragged after page 3: the order is 2, 3, 1
    drag_thumb(page, 0, 2)
    expect(page.locator(".message.success").last).to_contain_text("déplacée")
    assert on_page(page, 2) == ["Sur un"]
    assert on_page(page, 1) == ["Sur trois"]
    assert on_page(page, 0) == []
    # a PDF of three pages inserted after page 1: the cases move three ranks further
    T._go(page, 0)
    with page.expect_file_chooser() as chooser:
        ui.click_command(page, "Insérer un PDF")
    chooser.value.set_files(files=[{"name": "ajout.pdf", "mimeType": "application/pdf",
                                    "buffer": e03_pdfs.pages_pdf()}])
    expect(page.locator(".thumb")).to_have_count(6)
    assert on_page(page, 5) == ["Sur un"]
    assert on_page(page, 4) == ["Sur trois"]
    # Annuler the insertion (its pages bear no case): no question, the cases back to 2 and 3
    page.locator("#btn-undo").click()
    expect(page.locator(".thumb")).to_have_count(3)
    assert on_page(page, 2) == ["Sur un"]
    assert on_page(page, 1) == ["Sur trois"]
    # Annuler the move: back to their first pages; Rétablir: moved again
    page.locator("#btn-undo").click()
    page.wait_for_function("Editor.state.doc.undo_name === null")
    assert on_page(page, 0) == ["Sur un"]
    assert on_page(page, 2) == ["Sur trois"]
    page.locator("#btn-redo").click()
    page.wait_for_function("Editor.state.doc.undo_name === 'move'")
    assert on_page(page, 2) == ["Sur un"]
    assert on_page(page, 1) == ["Sur trois"]
    # Valider writes on the page the case is on now
    ui.open_task(page, "Ajouter")
    T._go(page, 2)
    page.locator(C.CASE).filter(visible=True).get_by_label(T.AREA).press("Control+Enter")
    expect(page.locator(".message.success").last).to_have_text("Texte ajouté.")
    assert texts(page) == [(2, "Sur un")]
    assert asked["asked"] == []


def test_removing_a_page_with_cases_asks_first(page, ui):
    state = C.confirms(page)
    T._open(page, ui)
    C.arm(page, ui)
    T._go(page, 1)
    C.lay(page, 0.2, 0.2, "Deux a")
    C.lay(page, 0.5, 0.6, "Deux b")
    T._go(page, 2)
    C.lay(page, 0.3, 0.3, "Trois")
    # Supprimer page 2, refused: nothing removed, the cases stay
    T._go(page, 1)
    state["accept"] = False
    ui.click_command(page, "Supprimer")
    page.wait_for_timeout(300)
    assert len(state["asked"]) == 1
    assert "page 2\u00a0: 2 zones" in state["asked"][0] and "2 zones de texte ouvertes" in state["asked"][0]
    expect(page.locator(".thumb")).to_have_count(3)
    expect(page.locator(C.CASE)).to_have_count(3)
    # accepted: page 2 and its cases gone, the case of page 3 follows its page (now page 2)
    state["accept"] = True
    ui.click_command(page, "Supprimer")
    expect(page.locator(".thumb")).to_have_count(2)
    expect(page.locator(C.CASE)).to_have_count(1)
    assert on_page(page, 1) == ["Trois"]
    # Annuler the deletion (no page removed): no question, the page comes back, the case to page 3
    page.locator("#btn-undo").click()
    expect(page.locator(".thumb")).to_have_count(3)
    assert on_page(page, 2) == ["Trois"]
    assert len(state["asked"]) == 2
    # a case on page 2, then Rétablir the deletion of page 2: asked, refused, nothing done
    T._go(page, 1)
    C.lay(page, 0.4, 0.4, "Sur la page rendue")
    state["accept"] = False
    page.locator("#viewer").evaluate("() => document.activeElement.blur()")
    page.locator("#btn-redo").click()
    page.wait_for_timeout(300)
    assert len(state["asked"]) == 3 and "« Rétablir » la suppression des pages" in state["asked"][2]
    assert "page 2 : 1 zone" in state["asked"][2]
    expect(page.locator(".thumb")).to_have_count(3)
    assert doc(page)["can_redo"] is True
    # accepted: the page and its case gone, « Trois » on page 2 again
    state["accept"] = True
    page.locator("#btn-redo").click()
    expect(page.locator(".thumb")).to_have_count(2)
    assert on_page(page, 1) == ["Trois"]
    expect(page.locator(C.CASE)).to_have_count(1)


def test_annuler_an_insertion_that_bears_a_case_asks_first(page, ui):
    state = C.confirms(page)
    T._open(page, ui)
    with page.expect_file_chooser() as chooser:
        ui.click_command(page, "Insérer un PDF")
    chooser.value.set_files(files=[{"name": "ajout.pdf", "mimeType": "application/pdf",
                                    "buffer": e03_pdfs.pages_pdf()}])
    expect(page.locator(".thumb")).to_have_count(6)
    C.arm(page, ui)
    T._go(page, 2)
    C.lay(page, 0.3, 0.3, "Sur une page insérée")
    T._go(page, 5)
    C.lay(page, 0.3, 0.3, "Sur la dernière")
    state["accept"] = False
    page.locator("#viewer").evaluate("() => document.activeElement.blur()")
    page.keyboard.press("Control+z")
    page.wait_for_timeout(300)
    assert len(state["asked"]) == 1 and "« Annuler » l'insertion des pages" in state["asked"][0]
    assert "page 3 : 1 zone" in state["asked"][0]
    expect(page.locator(".thumb")).to_have_count(6)
    state["accept"] = True
    page.keyboard.press("Control+z")
    expect(page.locator(".thumb")).to_have_count(3)
    expect(page.locator(C.CASE)).to_have_count(1)
    assert on_page(page, 2) == ["Sur la dernière"]


def test_ctrl_z_in_a_field_and_the_history_outside_keep_the_cases(page, ui):
    asked = C.confirms(page)
    T._open(page, ui)
    T._add(page, ui, "Bleu", 0.2, 0.2)
    obj = T._one(page, "Bleu")
    revision = doc(page)["revision"]
    C.arm(page, ui)
    area = C.lay(page, 0.5, 0.6, "Saisie")
    T._go(page, 1)
    other = C.lay(page, 0.3, 0.3, "Autre page")
    T._go(page, 0)
    # Ctrl+Z in the field undoes its typing only; Ctrl+Y gives it back
    area.click()
    area.press("Control+z")
    assert area.evaluate("(e) => e.value") != "Saisie"
    area.press("Control+y")
    expect(area).to_have_js_property("value", "Saisie")
    assert doc(page)["revision"] == revision and texts(page) == [(0, "Bleu")]
    expect(other).to_have_js_property("value", "Autre page")
    # Annuler outside a case: the document goes back, no question, the cases stay
    page.locator("#btn-undo").click()
    page.wait_for_function("Editor.state.doc.can_undo === false")
    expect(page.locator(C.FRAME).filter(visible=True)).to_have_count(0)
    assert texts(page) == []
    expect(area).to_have_js_property("value", "Saisie")
    assert on_page(page, 1) == ["Autre page"]
    T._go(page, 0)
    # Rétablir: the blue text and its frame come back
    page.locator("#btn-redo").click()
    page.wait_for_function("Editor.state.doc.can_redo === false")
    C.frame_matches(page, obj)
    expect(area).to_have_js_property("value", "Saisie")
    # a reopened text taken out by Annuler stays open as a new text; Valider adds it
    T._hover(page, obj)
    page.mouse.click(*T._centre(page, obj))
    reopened = page.locator(f"{C.CASE}.e19-editing")
    expect(reopened.get_by_label(T.AREA)).to_have_js_property("value", "Bleu")
    serial = reopened.get_attribute("data-case")
    case = page.locator(f'{C.CASE}[data-case="{serial}"]')
    case.get_by_label(T.AREA).fill("Bleu repris")
    page.locator("#viewer").evaluate("() => document.activeElement.blur()")
    page.keyboard.press("Control+z")
    page.wait_for_function("Editor.state.doc.can_undo === false")
    expect(case).not_to_have_class(re.compile(r"\be19-editing\b"))
    expect(page.locator(".e19-cover")).to_have_count(0)
    expect(case.get_by_label(T.AREA)).to_have_js_property("value", "Bleu repris")
    case.get_by_label(T.AREA).press("Control+Enter")
    expect(page.locator(".message.success").last).to_have_text("Texte ajouté.")
    assert texts(page) == [(0, "Bleu repris")]
    expect(area).to_have_js_property("value", "Saisie")
    assert asked["asked"] == []

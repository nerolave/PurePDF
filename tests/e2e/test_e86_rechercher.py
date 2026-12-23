"""Step 86, the field « Rechercher » of the top bar and its panel (recette 86, points 1 to 4), by
Playwright without a real window. The keys and the rules kept from step 49 are in test_e49_*.py."""

from __future__ import annotations

import pymupdf
import pytest
from playwright.sync_api import expect

from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401 - autouse: never the real folder of the preferences
from test_e71_glisser_au_doigt import finger_page  # noqa: F401
from test_e84_proposition import _scan, quick_ocr  # noqa: F401

FIELD = "#find-input"
PANEL = "#find-panel"
HITS = "#find-hits [role=option]"
COMMANDS = "#palette-list [role=option]"
COUNT = "#find-count"


def _doc(pages=4, per_page=3, line="Le montant de la facture est joint") -> bytes:
    with pymupdf.open() as doc:
        for n in range(pages):
            p = doc.new_page()
            for i in range(per_page):
                p.insert_text((60, 90 + 200 * i / max(1, per_page / 3)), f"{line} {n + 1}.{i + 1}", fontsize=11)
        return doc.tobytes()


def _open(page, ui, data=None, name="contrat.pdf", pages=4):
    ui.open_bytes(page, name, data or _doc())
    ui.wait_open(page, name, pages)


def _chosen(page):
    return page.evaluate("""() => { const li = document.getElementById(
        document.getElementById('find-input').getAttribute('aria-activedescendant'));
      return li && li.getAttribute('aria-selected') === 'true' ? li.querySelector('span').textContent : null; }""")


# ---- point 1: always there --------------------------------------------------------------------

@pytest.mark.parametrize("width", [560, 640, 760, 899, 900, 960, 1024, 1280, 1920])
@pytest.mark.parametrize("opened", [False, True], ids=["home", "document"])
def test_the_field_then_the_share_end_the_bar_and_nothing_overflows(page, ui, width, opened):
    page.set_viewport_size({"width": width, "height": 720})
    if opened:
        _open(page, ui, name="Contrat de prestation signe par les deux parties.pdf")
    page.wait_for_timeout(200)
    got = page.evaluate("""() => {
      const shown = (id) => { const r = document.getElementById(id).getBoundingClientRect(); return r.width ? r.toJSON() : null; };
      const bar = document.getElementById('toolbar');
      return {field: shown('find-input'), lens: shown('btn-find'), share: shown('btn-share'), over: bar.scrollWidth - bar.clientWidth,
              label: getComputedStyle(document.getElementById('btn-share')).fontSize,
              right: Math.max(...[...bar.children].filter((e) => e.getClientRects().length).map((e) => e.getBoundingClientRect().right))};
    }""")
    assert got["over"] <= 0 and got["right"] <= width, got
    assert got["share"]["right"] == got["right"], got
    if width < 900:
        assert got["field"] is None and got["lens"]["right"] <= got["share"]["left"], got
        assert got["share"]["width"] <= 40 and got["label"] == "0px", got
    else:
        assert got["lens"] is None and 100 < got["field"]["width"] and got["field"]["right"] < got["share"]["left"], got


def test_the_magnifier_of_a_narrow_window_opens_the_field(page, ui):
    page.set_viewport_size({"width": 760, "height": 720})
    _open(page, ui)
    page.get_by_role("button", name="Rechercher", exact=True).click()
    expect(page.locator(FIELD)).to_be_focused()
    page.keyboard.type("facture")
    expect(page.locator(COUNT)).to_have_text("1 sur 12")
    box = page.locator(PANEL).bounding_box()
    assert box["x"] >= 0 and box["x"] + box["width"] <= 760
    page.keyboard.press("Escape")
    expect(page.locator(FIELD)).to_be_hidden()
    expect(page.locator("#btn-find")).to_be_focused()
    # a click elsewhere puts the magnifier back too
    page.locator("#btn-find").click()
    expect(page.locator(FIELD)).to_be_visible()
    page.locator(FIELD).fill("")
    page.locator("#side").click(position={"x": 5, "y": 5})
    expect(page.locator(FIELD)).to_be_hidden()


# ---- point 2: the passages, then the commands -------------------------------------------------

def test_typing_shows_the_passages_with_their_page_then_the_commands(page, ui):
    _open(page, ui)
    page.locator(FIELD).click()
    expect(page.locator(PANEL)).to_be_hidden()
    page.keyboard.type("facture")
    expect(page.locator(HITS)).to_have_count(12)
    expect(page.locator("#find-total")).to_have_text("12 résultats")
    first = page.locator(HITS).first
    expect(first.locator("b")).to_have_text("facture")
    expect(first.locator("span")).to_contain_text("montant de la facture est joint 1.1")
    expect(first.locator("small")).to_have_text("page 1")
    expect(page.locator(HITS).last.locator("small")).to_have_text("page 4")
    # those of the page shown, and of the page drawn after it: one in the colour of the current one
    expect(page.locator(".find-hit").nth(2)).to_be_attached()
    expect(page.locator(".find-cur")).to_have_count(1)
    expect(page.locator(COMMANDS).first).to_have_text("Chercher et masquer « facture »Structure")
    order = page.evaluate("""() => document.getElementById('find-hits').compareDocumentPosition(
        document.getElementById('palette-list')) & Node.DOCUMENT_POSITION_FOLLOWING""")
    assert order


def test_a_click_on_a_passage_goes_to_it(page, ui):
    _open(page, ui)
    page.keyboard.press("Control+f")
    page.keyboard.type("facture")
    page.locator(HITS).nth(10).click()
    expect(page.locator(PANEL)).to_be_hidden()
    expect(page.locator(COUNT)).to_have_text("11 sur 12")
    page.wait_for_function("Editor.state.page === 3")
    expect(page.locator('.page-slot[data-page="3"] .find-cur')).to_have_count(1)
    expect(page.locator(FIELD)).to_be_focused()
    # and the keys go on from there
    page.keyboard.press("Shift+Enter")
    expect(page.locator(COUNT)).to_have_text("10 sur 12")


def test_the_arrows_go_through_the_passages_then_the_commands(page, ui):
    _open(page, ui, _doc(1, 2, "Le zoom de la page"), pages=1)
    page.keyboard.press("Control+f")
    page.keyboard.type("zoom")
    expect(page.locator(HITS)).to_have_count(2)
    assert _chosen(page) == "Le zoom de la page 1.1 Le zoom de la page 1.2"[:len(_chosen(page))]
    page.keyboard.press("ArrowDown")
    expect(page.locator(COUNT)).to_have_text("2 sur 2")
    page.keyboard.press("ArrowDown")
    assert _chosen(page) == "Chercher et masquer « zoom »"
    page.keyboard.press("ArrowDown")
    assert _chosen(page) == "Zoom avant"
    page.keyboard.press("Enter")
    page.wait_for_function("Editor.state.zoom > 1.01")
    expect(page.locator(PANEL)).to_be_hidden()
    expect(page.locator(FIELD)).to_have_value("")
    # loops: up from the first passage, the last command
    page.keyboard.press("Control+f")
    expect(page.locator(HITS)).to_have_count(2)
    page.keyboard.press("ArrowUp")
    assert _chosen(page) == page.locator(COMMANDS).last.locator("span").text_content()


def test_enter_runs_the_command_when_no_passage_answers(page, ui):
    _open(page, ui)
    page.keyboard.press("Control+f")
    page.keyboard.type("signature")
    page.keyboard.press("Enter")   # at once: the answer of the search is waited for
    expect(page.get_by_role("dialog", name="Signature")).to_be_visible()
    expect(page.locator(PANEL)).to_be_hidden()


def test_chercher_et_masquer_takes_the_text(page, ui):
    _open(page, ui)
    page.keyboard.press("Control+f")
    page.keyboard.type("facture")
    page.locator(COMMANDS).filter(has_text="Chercher et masquer").first.click()
    field = page.locator("#cav-free-text")
    expect(field).to_have_value("facture")
    expect(field).to_be_focused()
    assert page.evaluate("Editor.state.doc.modified") is False


def test_many_passages_are_drawn_as_the_list_is_scrolled(page, ui):
    _open(page, ui, _doc(10, 30, "mot"), pages=10)
    page.keyboard.press("Control+f")
    page.keyboard.type("mot")
    expect(page.locator("#find-total")).to_have_text("300 résultats")
    expect(page.locator(HITS)).to_have_count(100)
    page.locator("#find-hits").evaluate("e => { e.scrollTop = e.scrollHeight; }")
    expect(page.locator(HITS)).to_have_count(200)
    page.keyboard.press("ArrowUp")     # from the first one: the last command, then the last passage
    page.keyboard.press("ArrowUp") if "Chercher" in (_chosen(page) or "") else None
    page.wait_for_function("document.getElementById('find-input').getAttribute('aria-activedescendant')")
    for _ in range(page.locator(COMMANDS).count()):
        if page.locator(COUNT).text_content() == "300 sur 300":
            break
        page.keyboard.press("ArrowUp")
    expect(page.locator(COUNT)).to_have_text("300 sur 300")
    expect(page.locator("#find-opt-299")).to_be_in_viewport()
    page.locator("#find-hits").evaluate("e => { e.scrollTop = 0; }")
    expect(page.locator(HITS).first).not_to_have_attribute("id", "find-opt-249")


def test_a_text_of_the_document_is_shown_as_text(page, ui):
    evil = "<img src=x onerror=window.__evil=1> cible <b>gras</b>"
    _open(page, ui, _doc(1, 1, evil), pages=1)
    page.keyboard.press("Control+f")
    page.keyboard.type("cible")
    expect(page.locator(HITS)).to_have_count(1)
    expect(page.locator(HITS).first.locator("span")).to_contain_text("cible <b>gras</b>")
    page.locator(FIELD).fill("<img src=x onerror=window.__evil=1>")
    expect(page.locator(HITS)).to_have_count(1)
    expect(page.locator(PANEL + " img")).to_have_count(0)
    expect(page.locator(COMMANDS).first).to_contain_text("« <img src=x onerror=window.__evil=1> »")
    assert page.evaluate("window.__evil") is None


def test_a_text_found_nowhere_says_it(page, ui):
    _open(page, ui)
    page.keyboard.press("Control+f")
    page.keyboard.type("ornithorynque")
    expect(page.locator(COUNT)).to_have_text("Aucun résultat")
    expect(page.locator("#find-said")).to_have_text("Aucun passage ne contient « ornithorynque ».")
    page.keyboard.press("Enter")
    expect(page.locator(PANEL)).to_be_visible()


def test_without_a_document_the_field_finds_the_commands(page):
    page.keyboard.press("Control+f")
    expect(page.locator(FIELD)).to_be_focused()
    page.keyboard.type("à propos")
    expect(page.locator(COMMANDS).first).to_be_visible()
    expect(page.locator("#find-hits-cap")).to_be_hidden()
    expect(page.locator(COUNT)).to_have_text("")
    page.keyboard.press("Escape")
    expect(page.locator(PANEL)).to_be_hidden()


# ---- point 3: the keys ------------------------------------------------------------------------

def test_ctrl_k_lists_the_commands_and_gives_the_search_back(page, ui):
    _open(page, ui)
    page.keyboard.press("Control+f")
    page.keyboard.type("facture")
    expect(page.locator(COUNT)).to_have_text("1 sur 12")
    page.keyboard.press("Enter")
    page.keyboard.press("Enter")
    expect(page.locator(COUNT)).to_have_text("2 sur 12")
    page.keyboard.press("Control+k")
    expect(page.locator(FIELD)).to_have_value("")
    expect(page.locator(FIELD)).to_have_attribute("aria-label", "Commande à lancer")
    assert page.locator(COMMANDS).count() > 20
    page.keyboard.press("Escape")
    expect(page.locator(FIELD)).to_have_value("facture")
    expect(page.locator(COUNT)).to_have_text("2 sur 12")
    # a text that names no command is looked for in the document by Entrée
    page.keyboard.press("Control+k")
    page.keyboard.type("montant")
    page.keyboard.press("Enter")
    expect(page.locator(FIELD)).to_have_value("montant")
    expect(page.locator(COUNT)).to_have_text("1 sur 12")
    expect(page.locator(HITS)).to_have_count(12)


def test_escape_ends_the_search_and_the_next_ctrl_f_has_its_text(page, ui):
    _open(page, ui)
    page.locator("#btn-fit").focus()
    page.keyboard.press("Control+f")
    page.keyboard.type("facture")
    expect(page.locator(COUNT)).to_have_text("1 sur 12")
    page.keyboard.press("Escape")
    expect(page.locator(".find-hit")).to_have_count(0)
    expect(page.locator(FIELD)).to_have_value("")
    expect(page.locator("#btn-fit")).to_be_focused()
    page.keyboard.press("Control+f")
    expect(page.locator(FIELD)).to_have_value("facture")
    expect(page.locator(COUNT)).to_have_text("1 sur 12")


def test_tab_goes_through_the_field_its_buttons_and_the_foot_of_the_panel(page, ui):
    _open(page, ui)
    page.locator("#btn-redo").focus()
    page.locator(FIELD).focus()
    page.keyboard.type("facture")
    expect(page.locator(COUNT)).to_have_text("1 sur 12")
    seen = []
    for _ in range(5):
        page.keyboard.press("Tab")
        seen.append(page.evaluate("document.activeElement.id"))
    assert seen == ["find-prev", "find-next", "find-close", "find-case", "btn-share"]
    expect(page.locator(PANEL)).to_be_hidden()
    expect(page.locator(COUNT)).to_have_text("1 sur 12")   # the search stays


def test_a_click_on_the_page_closes_the_panel_and_keeps_the_search(page, ui):
    _open(page, ui)
    page.keyboard.press("Control+f")
    page.keyboard.type("facture")
    expect(page.locator(HITS)).to_have_count(12)
    page.locator("#viewer").click(position={"x": 100, "y": 500})
    expect(page.locator(PANEL)).to_be_hidden()
    expect(page.locator(COUNT)).to_have_text("1 sur 12")
    expect(page.locator(".find-cur")).to_have_count(1)


def test_closing_the_document_empties_the_field(page, ui):
    _open(page, ui)
    page.keyboard.press("Control+f")
    page.keyboard.type("facture")
    page.keyboard.press("Enter")
    page.locator("#btn-close").click()
    page.wait_for_function("!Editor.state.doc")
    expect(page.locator(FIELD)).to_have_value("")
    expect(page.locator(COUNT)).to_have_text("")


def test_with_a_finger(finger_page, ui):  # noqa: F811
    page = finger_page
    page.locator(FIELD).tap() if page.locator(FIELD).is_visible() else page.locator("#btn-find").tap()
    page.keyboard.type("page")
    expect(page.locator(PANEL)).to_be_visible()
    page.wait_for_timeout(600)       # the answers are drawn
    rows = page.locator(PANEL + " [role=option]").all()[:3]
    assert rows
    for row in rows:
        assert row.bounding_box()["height"] >= 44


# ---- point 4: a document without text ----------------------------------------------------------

def test_a_document_without_text_offers_to_read_it(quick_ocr, make_page, server, ui):  # noqa: F811
    page = make_page(server)
    _open(page, ui, _scan(), "scan.pdf", 2)
    page.keyboard.press("Control+f")
    page.keyboard.type("total")
    expect(page.locator("#find-note")).to_have_text(
        "Ce document ne contient pas de texte. La reconnaissance du texte le rend cherchable.")
    page.locator("#find-ocr").click()
    expect(page.locator(".message.success").last).to_have_text("2 pages reconnues (1, 2).", timeout=15000)
    # the search is made again on the text read
    expect(page.locator(COUNT)).to_have_text("1 sur 2")
    page.locator(FIELD).click()
    expect(page.locator(HITS)).to_have_count(2)
    expect(page.locator("#find-note")).to_have_text("")
    expect(page.locator("#find-ocr")).to_be_hidden()

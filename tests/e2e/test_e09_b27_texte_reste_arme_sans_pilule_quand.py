"""B27: « Texte » stayed armed, without a pill, when « Cocher » took the pill.

Recette 09, point 8 (the pill of the tool in use: one tool at a time, « Quitter » and Échap
leave it). Editor.showToolPill put the pill of a new tool in the place of the pill of the tool
before without leaving that tool: « Texte » armed, then « Cocher » armed, a click on the page
posed the mark of Cocher and opened a text block too. Expected, for every tool with a pill
(Texte, Cocher, Modifier le paragraphe, Modifier la ligne, Corriger le texte, Corriger le scan,
a Signature being placed): arming another one leaves the first, so one tool only is on and the
pill is the pill of the last one; a text modified in « Modifier le paragraphe » is not dropped
without the usual question, asked once.
"""

from __future__ import annotations

import pytest
from playwright.sync_api import expect

from app.engine import ocr
from fixtures import e05_pdfs
from fixtures import e08_cocher_pdfs as fc

QUESTION = "Abandonner le texte en cours de modification\u00a0?"

# tool -> (name in the pill, JS expression true while the tool is on)
TOOLS = {
    "Texte": ("Texte", "document.getElementById('tool-text').getAttribute('aria-pressed') === 'true'"),
    "Cocher": ("Cocher", "document.getElementById('tool-cocher').getAttribute('aria-pressed') === 'true'"),
    "Modifier le paragraphe": ("Modifier le paragraphe",
                               "document.getElementById('tool-richtext-paragraph').getAttribute('aria-pressed') === 'true'"),
    "Modifier la ligne": ("Modifier la ligne",
                          "document.getElementById('tool-richtext-line').getAttribute('aria-pressed') === 'true'"),
    "Corriger le texte": ("Corriger le texte",
                          "document.getElementById('tool-textedit').getAttribute('aria-pressed') === 'true'"),
    "Corriger le scan": ("Corriger le scan",
                         "document.getElementById('tool-ocr-fix').getAttribute('aria-pressed') === 'true'"),
    "Signature": ("Signature", "!!document.querySelector('.e03-image')"),
}
PAIRS = [(a, b) for a in TOOLS for b in TOOLS if a != b]


@pytest.fixture
def tool_page(monkeypatch, make_page, server):
    """The page, with the languages of the OCR found (« Corriger le scan » turns on)."""
    found = e05_pdfs.tessdata_dir()
    assert found is not None, "no tessdata folder with fra and eng above tests/"
    monkeypatch.setenv(ocr.ENV, str(found))
    return make_page(server)


def _open(page, ui):
    ui.open_bytes(page, "nature.pdf", fc.form_pdf())
    ui.wait_open(page, "nature.pdf", 3)
    page.wait_for_function("document.getElementById('page-image').complete")


def _pill(page):
    return page.locator("#tool-pill")


def _stroke(page, canvas):
    box = canvas.bounding_box()
    points = [(0.1, 0.5), (0.3, 0.3), (0.6, 0.7), (0.9, 0.4)]
    xs = [(box["x"] + box["width"] * px, box["y"] + box["height"] * py) for px, py in points]
    page.mouse.move(*xs[0])
    page.mouse.down()
    for x, y in xs[1:]:
        page.mouse.move(x, y, steps=4)
    page.mouse.up()


def _arm(page, ui, tool):
    """Turn `tool` on by its real gestures; its pill is then the one shown."""
    if tool == "Signature":
        dialog = ui.signature_tab(page, "Dessiner")
        _stroke(page, dialog.get_by_label("Cadre de dessin"))
        dialog.get_by_role("button", name="Poser la signature seule").click()
        expect(dialog).to_have_count(0)
        expect(page.locator(".e03-image")).to_have_count(1)
    else:
        button = ui.command(page, tool)
        expect(button).to_have_attribute("aria-pressed", "false")
        button.click()
    expect(_pill(page)).to_be_visible()
    expect(_pill(page).locator("b")).to_have_text(TOOLS[tool][0])


def _on(page):
    return [t for t, (_n, js) in TOOLS.items() if page.evaluate(js)]


def _screen(page, x, y):
    box = page.locator("#page-image").bounding_box()
    s = box["width"] / page.evaluate("Editor.state.doc.pages[Editor.state.page].width")
    return box["x"] + x * s, box["y"] + y * s


def _beside_first_box(page):
    _kind, (cx, cy), side = fc.BOXES[0][0]
    return _screen(page, cx + side / 2 + 3, cy - 2)


def test_texte_then_cocher_a_click_poses_a_mark_and_no_text_block(page, ui):
    _open(page, ui)
    _arm(page, ui, "Texte")
    _arm(page, ui, "Cocher")
    assert _on(page) == ["Cocher"]
    page.mouse.click(*_beside_first_box(page))
    expect(page.locator(".e08c-mark")).to_have_count(1)
    page.wait_for_timeout(400)
    expect(page.locator(".e03-text")).to_have_count(0)
    expect(page.get_by_label("Texte à ajouter")).to_have_count(0)


def test_cocher_then_texte_a_click_opens_a_text_block_and_no_mark(page, ui):
    _open(page, ui)
    _arm(page, ui, "Cocher")
    _arm(page, ui, "Texte")
    assert _on(page) == ["Texte"]
    page.mouse.click(*_beside_first_box(page))
    expect(page.get_by_label("Texte à ajouter")).to_have_count(1)
    page.wait_for_timeout(400)
    expect(page.locator(".e08c-mark")).to_have_count(0)


@pytest.mark.parametrize(("first", "second"), PAIRS)
def test_one_tool_with_a_pill_at_a_time(tool_page, ui, first, second):
    page = tool_page
    _open(page, ui)
    _arm(page, ui, first)
    assert _on(page) == [first]
    _arm(page, ui, second)
    page.wait_for_timeout(200)
    assert _on(page) == [second], f"{first} then {second}: tools on {_on(page)}"
    # « Quitter » of the pill leaves the last tool: nothing is on any more
    _pill(page).get_by_role("button", name="Quitter").click()
    expect(_pill(page)).to_be_hidden()
    assert _on(page) == []


def _modified_zone(page, ui):
    _open(page, ui)
    _arm(page, ui, "Modifier le paragraphe")
    blocks = page.evaluate("Editor.api('/api/richtext/analyze', {json: {page: 0}})")["blocks"]
    title = next(b for b in blocks if "Page 1" in b["text"])
    r = title["display_rect"]
    page.mouse.click(*_screen(page, (r[0] + r[2]) / 2, (r[1] + r[3]) / 2))
    zone = page.locator(".e07-zone")
    expect(zone).to_be_visible()
    page.keyboard.press("Control+End")
    page.keyboard.type(" MOT AJOUTE")
    expect(zone).to_contain_text("MOT AJOUTE")


def _answers(page):
    state = {"accept": False, "asked": []}

    def on_dialog(d):
        state["asked"].append(d.message)
        d.accept() if state["accept"] else d.dismiss()

    page.on("dialog", on_dialog)
    return state


def test_a_modified_text_asks_once_before_another_tool_takes_the_pill(page, ui):
    """Refused, the text, its mode and its pill stay and Cocher is not armed; accepted (once),
    the zone closes, the mode is left and Cocher alone is on."""
    _modified_zone(page, ui)
    state = _answers(page)
    rail = page.get_by_role("navigation", name="Tâches").get_by_role(
        "button", name=ui.task_of_command(page, "Cocher"), exact=True)
    rail.click()
    page.wait_for_timeout(300)
    assert state["asked"] == [QUESTION]
    expect(page.locator(".e07-zone")).to_contain_text("MOT AJOUTE")
    assert _on(page) == ["Modifier le paragraphe"]
    expect(_pill(page).locator("b")).to_have_text("Modifier le paragraphe")

    state["accept"] = True
    _arm(page, ui, "Cocher")
    expect(page.locator(".e07-zone")).to_have_count(0)
    assert state["asked"] == [QUESTION, QUESTION]
    assert _on(page) == ["Cocher"]


def test_a_tool_whose_text_is_kept_stays_and_the_new_pill_is_left(page, ui):
    """The contract of Editor.showToolPill for a script of a tool: when the tool before keeps a
    modified text (its question answered no), it stays the tool in use with its pill, and the
    new tool is told to leave (its onQuit), after showToolPill has returned."""
    _modified_zone(page, ui)
    state = _answers(page)
    page.evaluate("""() => {
      window.__b27 = {quit: 0, returned: false};
      window.__b27.pill = Editor.showToolPill({name: "Essai", onQuit: () => {
        window.__b27.quit += 1; window.__b27.early = !window.__b27.returned; }});
      window.__b27.returned = true;
    }""")
    page.wait_for_function("window.__b27.quit === 1")
    assert state["asked"] == [QUESTION]
    assert page.evaluate("window.__b27.early") is False
    expect(page.locator(".e07-zone")).to_contain_text("MOT AJOUTE")
    assert _on(page) == ["Modifier le paragraphe"]
    expect(_pill(page).locator("b")).to_have_text("Modifier le paragraphe")
    assert page.evaluate("window.__b27.pill.isConnected") is False

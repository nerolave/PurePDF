"""Step 38, links followed on the page: points 1 to 5 and 8 of the recipe, and the PDF of the human.

The corpus (tests/fixtures/e38_pdfs.py) is opened by its path, so that a link to another PDF
finds its neighbour. Each link is clicked at the centre of its zone (.e38-zone, placed by
liens.js from the reading of the engine), with the mouse, as a user does. The opening of an
address goes through app.engine.liens._open_external, replaced by a record (declared substitution,
recipe point 9): the server of these tests runs in the process of pytest.
"""

from __future__ import annotations

from pathlib import Path

import pymupdf
import pytest
from playwright.sync_api import expect

from app.engine import liens
from bandeaux import close_banners
from fixtures import e38_pdfs

KEYS = [k for k, *_ in e38_pdfs.LINKS]
SAMPLES = Path(__file__).resolve().parents[2]
SAMPLES = next((p / "echantillons" / "liens" for p in [SAMPLES, *SAMPLES.parents]
                if (p / "echantillons" / "liens").is_dir()), SAMPLES / "echantillons" / "liens")

VIEW = """() => {
  const v = document.getElementById('viewer'), s = getComputedStyle(v), i = Editor.state.page;
  const slot = v.querySelector('.page-slot[data-page="' + i + '"]'), z = Editor.state.zoom;
  return { page: i, zoom: z, y: (v.scrollTop + parseFloat(s.paddingTop) - slot.offsetTop) / z,
           x: (v.scrollLeft + parseFloat(s.paddingLeft) - slot.offsetLeft) / z,
           bottom: v.scrollTop + v.clientHeight >= v.scrollHeight - 1,
           wide: v.scrollWidth > v.clientWidth + 1,
           availW: v.clientWidth - parseFloat(s.paddingLeft) - parseFloat(s.paddingRight) - 2,
           availH: v.clientHeight - parseFloat(s.paddingTop) - parseFloat(s.paddingBottom) };
}"""


@pytest.fixture
def opened(monkeypatch):
    calls = []
    monkeypatch.setattr(liens, "_open_external", calls.append)
    return calls


def open_corpus(page, ui, folder: Path) -> Path:
    path = e38_pdfs.liens_pdf(folder)
    page.evaluate("p => Editor._openPath(p)", str(path))
    ui.wait_open(page, "liens.pdf", e38_pdfs.PAGES)
    expect(page.locator("#messages")).to_contain_text("Document ouvert")
    close_banners(page)  # over the first links for five seconds (step 85)
    return path


def zone(page, key: str, on: int = 0):
    z = page.locator(f'.page-slot[data-page="{on}"] .e38-zone[data-id="{KEYS.index(key) if on == 0 else 0}"]')
    expect(z).to_have_count(1)
    return z


def centre(page, key: str, on: int = 0):
    z = zone(page, key, on)
    z.scroll_into_view_if_needed()
    box = z.bounding_box()
    return box["x"] + box["width"] / 2, box["y"] + box["height"] / 2


def click_link(page, key: str, on: int = 0, **kw):
    x, y = centre(page, key, on)
    page.mouse.move(x, y)
    page.mouse.click(x, y, **kw)


def settled(page, want_page: int):
    page.wait_for_function("p => Editor.state.page === p", arg=want_page)
    page.wait_for_timeout(250)
    return page.evaluate(VIEW)


def thumbnail(page, i: int):
    """The thumbnail of page i, the tab « Pages » of the pane chosen first (a PDF with bookmarks
    opens the pane on « Signets »)."""
    pages_tab = page.get_by_role("tablist", name="Volet de navigation").get_by_role("tab", name="Pages", exact=True)
    # always clicked: the bookmarks are read after the opening and switch the pane to « Signets »
    # unless the user chose a tab (liens.js, autoTab). Read first, « Pages » could still be the tab
    # shown, then be taken away under the click on the thumbnail (seen 2 times in 3 on 2026-11-28)
    pages_tab.click()
    return page.get_by_role("navigation", name="Vignettes des pages").get_by_role("button", name=f"Page {i + 1}", exact=True)


def test_hand_and_tooltip_over_a_link(page, ui, tmp_path):
    open_corpus(page, ui, tmp_path)
    x, y = centre(page, "xyz")
    page.mouse.move(x, y)
    tip = page.locator("#e38-tip")
    expect(tip).to_be_visible()
    expect(tip).to_have_text("Page 2")
    assert page.evaluate("([x, y]) => getComputedStyle(document.elementFromPoint(x, y)).cursor", [x, y]) == "pointer"
    for key, text in (("uri", "https://exemple.org/page?x=1&y=2"), ("gotor_dict", "Fichier autre.pdf, page 3"),
                      ("named_tree", "« chapitre(2) », page 6"), ("launch", "Lance un programme\u00a0: refusé")):
        page.mouse.move(*centre(page, key))
        expect(tip).to_have_text(text)
    # off any link: no hand, no tooltip
    page.mouse.move(x + 300, y)
    expect(tip).to_be_hidden()
    assert page.evaluate("([x, y]) => getComputedStyle(document.elementFromPoint(x, y)).cursor",
                         [x + 300, y]) != "pointer"


@pytest.mark.parametrize("key, want", [
    ("xyz", {"page": 1, "y": 100.0, "x": 100.0, "zoom": 2.0}),
    ("fith", {"page": 1, "y": 200.0, "fit": "width"}),
    ("fit", {"page": 1, "y": 0.0, "fit": "page"}),
    ("fitr", {"page": 1, "y": 300.0, "x": 100.0, "fit": "rect"}),
    ("named_old", {"page": 4, "y": 0.0, "fit": "page"}),
    ("cropped", {"page": 3, "y": 60.0}),
    ("turned", {"page": 2, "y": 100.0}),
])
def test_internal_link_goes_to_its_place_and_zoom(page, ui, tmp_path, key, want):
    open_corpus(page, ui, tmp_path)
    click_link(page, key)
    v = settled(page, want["page"])
    if "zoom" in want:
        assert abs(v["zoom"] - want["zoom"]) < 1e-3
    fit = want.get("fit")
    if fit == "width":
        assert abs(v["zoom"] - v["availW"] / 400) < 1e-3
    elif fit == "page":
        assert abs(v["zoom"] - min(v["availW"] / 400, v["availH"] / 600)) < 1e-3
    elif fit == "rect":
        assert abs(v["zoom"] - min(v["availW"] / 200, v["availH"] / 200)) < 1e-3
    assert abs(v["y"] - want["y"]) < 1.5 or v["bottom"], v
    if "x" in want and v["wide"]:
        assert abs(v["x"] - want["x"]) < 1.5, v


def test_named_destination_of_the_name_tree(page, ui, tmp_path):
    open_corpus(page, ui, tmp_path)
    click_link(page, "named_tree")
    v = settled(page, 5)
    assert abs(v["y"] - 100) < 1.5 or v["bottom"]


@pytest.mark.parametrize("key", ["missing_index", "missing_name", "missing_ref", "empty"])
def test_a_link_to_nowhere_says_so(page, ui, tmp_path, key):
    open_corpus(page, ui, tmp_path)
    click_link(page, key)
    expect(page.locator("#messages")).to_contain_text("Ce lien mène à une page qui n'existe pas.")
    assert page.evaluate("Editor.state.page") == 0


def test_an_address_opens_only_after_ouvrir(page, ui, tmp_path, opened):
    open_corpus(page, ui, tmp_path)
    click_link(page, "uri")
    dialog = page.get_by_role("dialog", name="Ouvrir cette adresse\u00a0?")
    expect(dialog).to_be_visible()
    expect(dialog).to_contain_text("Ouvrir https://exemple.org/page?x=1&y=2 dans votre navigateur\u00a0?")
    dialog.get_by_role("button", name="Annuler").click()
    expect(dialog).to_be_hidden()
    page.wait_for_timeout(300)
    assert opened == []
    # Échap closes it the same way
    click_link(page, "uri")
    expect(dialog).to_be_visible()
    page.keyboard.press("Escape")
    expect(dialog).to_be_hidden()
    page.wait_for_timeout(300)
    assert opened == []
    click_link(page, "uri")
    dialog.get_by_role("button", name="Ouvrir").click()
    expect(page.locator("#messages")).to_contain_text("Adresse ouverte dans votre navigateur.")
    assert opened == ["https://exemple.org/page?x=1&y=2"]
    click_link(page, "mailto")
    mail = page.get_by_role("dialog", name="Écrire ce message\u00a0?")
    expect(mail).to_contain_text("Ouvrir mailto:quelqu.un@exemple.org dans votre messagerie\u00a0?")
    mail.get_by_role("button", name="Ouvrir").click()
    expect(page.locator("#messages")).to_contain_text("Adresse transmise à votre messagerie.")
    assert opened[-1] == "mailto:quelqu.un@exemple.org"


@pytest.mark.parametrize("key, text", [
    ("javascript_uri", "seules les adresses http, https et mailto s'ouvrent"),
    ("file_uri", "seules les adresses http, https et mailto s'ouvrent"),
    ("launch", "Ce lien lance un programme\u00a0: PurePDF ne le suit pas, par sécurité."),
    ("launch_win", "Ce lien lance un programme\u00a0: PurePDF ne le suit pas, par sécurité."),
    ("javascript", "Ce lien exécute un script"),
    ("gotor_exe", "qui n'est pas un PDF"),
    ("gotor_unc", "sur un autre ordinateur du réseau"),
    ("gotor_absent", "Le fichier « absent.pdf » de ce lien est introuvable."),
])
def test_refused_links_say_why_and_open_nothing(page, ui, tmp_path, opened, key, text):
    open_corpus(page, ui, tmp_path)
    click_link(page, key)
    expect(page.locator("#messages")).to_contain_text(text)
    expect(page.locator("dialog[open]")).to_have_count(0)
    assert opened == [] and page.evaluate("Editor.state.doc.name") == "liens.pdf"


def test_a_link_to_another_pdf_opens_it_at_its_page(page, ui, tmp_path):
    open_corpus(page, ui, tmp_path)
    click_link(page, "gotor_dict")
    expect(page.locator("#doc-name")).to_have_text("autre.pdf")
    settled(page, 2)


def test_named_actions(page, ui, tmp_path):
    open_corpus(page, ui, tmp_path)
    click_link(page, "next")
    settled(page, 1)
    page.keyboard.press("Alt+ArrowLeft")
    settled(page, 0)
    click_link(page, "last")
    settled(page, 5)


def test_a_drag_from_a_link_does_not_follow_it(page, ui, tmp_path):
    open_corpus(page, ui, tmp_path)
    x, y = centre(page, "xyz")
    page.mouse.move(x - 40, y)
    page.mouse.down()
    page.mouse.move(x, y, steps=4)
    page.mouse.move(x + 40, y, steps=4)
    page.mouse.up()
    page.wait_for_timeout(400)
    assert page.evaluate("Editor.state.page") == 0
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x + 30, y + 2, steps=5)
    page.mouse.up()
    page.wait_for_timeout(400)
    assert page.evaluate("Editor.state.page") == 0


def test_under_a_tool_a_link_follows_by_ctrl_click_only(page, ui, tmp_path):
    open_corpus(page, ui, tmp_path)
    ui.command(page, "Texte").click()
    expect(page.locator("#tool-pill")).to_be_visible()
    x, y = centre(page, "next")
    page.mouse.move(x, y)
    expect(page.locator("#e38-tip")).to_be_hidden()
    page.keyboard.down("Control")
    page.mouse.move(x + 1, y)
    expect(page.locator("#e38-tip")).to_have_text("Page suivante")
    page.mouse.click(x + 1, y)
    page.keyboard.up("Control")
    settled(page, 1)
    # the tool got nothing of the Ctrl+click: no case of « Texte » open, its pill still there
    assert page.evaluate("Editor.inputPending()") is False
    expect(page.locator("#tool-pill")).to_be_visible()
    # a plain click under the tool stays the tool's: the link is not followed
    page.keyboard.press("Alt+ArrowLeft")
    settled(page, 0)
    x, y = centre(page, "next")
    page.mouse.click(x, y)
    page.wait_for_timeout(400)
    assert page.evaluate("Editor.state.page") == 0


def test_back_and_ahead(page, ui, tmp_path):
    open_corpus(page, ui, tmp_path)
    back = page.get_by_role("button", name="Précédent", exact=True)
    ahead = page.get_by_role("button", name="Suivant", exact=True)
    expect(back).to_be_disabled()
    expect(ahead).to_be_disabled()
    # a small scroll, which keeps the link of the click in view (no scroll before the click)
    page.locator("#viewer").evaluate("v => { v.scrollTop = 12; }")
    page.wait_for_timeout(250)
    before = page.evaluate(VIEW)
    click_link(page, "xyz")
    settled(page, 1)
    expect(back).to_be_enabled()
    page.keyboard.press("Alt+ArrowLeft")
    v = settled(page, 0)
    assert abs(v["y"] - before["y"]) < 1.5 and abs(v["zoom"] - before["zoom"]) < 1e-3
    expect(ahead).to_be_enabled()
    page.keyboard.press("Alt+ArrowRight")
    v = settled(page, 1)
    assert abs(v["y"] - 100) < 1.5 and abs(v["zoom"] - 2) < 1e-3
    back.click()
    settled(page, 0)
    ahead.click()
    settled(page, 1)
    # the history is the document's: another one empties it
    page.evaluate("p => Editor._openPath(p)", str(tmp_path / "autre.pdf"))
    ui.wait_open(page, "autre.pdf", 3)
    expect(back).to_be_disabled()
    expect(ahead).to_be_disabled()


def test_link_of_a_turned_page(page, ui, tmp_path):
    open_corpus(page, ui, tmp_path)
    thumbnail(page, 2).click()
    settled(page, 2)
    z = page.locator('.page-slot[data-page="2"] .e38-zone')
    expect(z).to_have_count(1)
    box = z.bounding_box()
    page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    settled(page, 0)


def _samples() -> list[Path]:
    files = sorted(SAMPLES.glob("*.pdf")) if SAMPLES.is_dir() else []
    if not files:
        pytest.skip("echantillons/liens/ is empty")
    return files


def test_human_pdf_every_link_is_followed_where_its_table_says(page, ui, opened):
    """Recipe point 9: each link of the PDF of the human, clicked, leads where PyMuPDF's table of
    the PDF says: its page for an internal link, the question with its address for an address."""
    for path in _samples():
        doc = pymupdf.open(path)
        table = [(i, l) for i in range(doc.page_count) for l in doc[i].get_links()]
        count = doc.page_count
        doc.close()
        with page.expect_response(lambda r: r.url.split("?")[0].endswith("/api/javascript")) as said:
            page.evaluate("p => Editor._openPath(p)", str(path))
            ui.wait_open(page, path.name, count)
        # the banner « JavaScript du PDF » is drawn, or not, with the state of this reply: it moves the
        # page down, so a link measured before it was clicked beside (seen on 2026-12-17)
        page.wait_for_function("id => (EditorJavascript.state() || {}).open_id === id",
                               arg=said.value.json()["open_id"])
        per_page: dict[int, int] = {}
        for i, l in table:
            n = per_page.get(i, 0)
            per_page[i] = n + 1
            thumbnail(page, i).click()
            settled(page, i)
            z = page.locator(f'.page-slot[data-page="{i}"] .e38-zone').nth(n)
            z.scroll_into_view_if_needed()
            box = z.bounding_box()
            page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
            if l["kind"] == pymupdf.LINK_URI:
                dialog = page.get_by_role("dialog", name="Ouvrir cette adresse\u00a0?")
                expect(dialog).to_contain_text(l["uri"])
                dialog.get_by_role("button", name="Annuler").click()
            elif l["kind"] == pymupdf.LINK_GOTO:
                settled(page, l["page"])
        assert opened == []

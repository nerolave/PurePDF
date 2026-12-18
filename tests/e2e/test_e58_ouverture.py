"""Step 58, recette points 1 and 11 in Chromium: « Affichage à l'ouverture ».

The zoom and the display chosen apply to a document that opens, never to the one shown when the
choice is made. The defaults (« 100 % », « Une page ») change nothing of the behaviour before.
"""

from __future__ import annotations

from playwright.sync_api import expect

from fixtures import e02_pdfs as f
from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401 - autouse: never the real folder of the preferences


def view(page):
    return page.locator("#panel-slot")


def open_view(page):
    page.get_by_role("navigation", name="Tâches").get_by_role("button", name="Options", exact=True).click()
    expect(view(page).get_by_role("heading", name="Documents")).to_be_visible()


def close_view(page):
    page.get_by_role("navigation", name="Tâches").get_by_role("button", name="Options", exact=True).click()


def zoom(page) -> float:
    return page.evaluate("Editor.state.zoom")


def room(page) -> dict:
    return page.evaluate("""() => { const v = document.getElementById('viewer'); const s = getComputedStyle(v);
      return {w: v.clientWidth - parseFloat(s.paddingLeft) - parseFloat(s.paddingRight) - 2,
              h: v.clientHeight - parseFloat(s.paddingTop) - parseFloat(s.paddingBottom) - 2}; }""")


def reopen(page, name):
    page.evaluate("Editor.closeDocument()")
    f.open_doc(page, f.words_pdf(), name)
    page.wait_for_function("(n) => Editor.state.doc && Editor.state.doc.name === n", arg=name)
    page.wait_for_timeout(300)


def test_by_default_a_document_opens_at_the_zoom_of_before(page):
    f.open_doc(page, f.words_pdf(), "a.pdf")
    assert zoom(page) == 1
    page.locator("#btn-zoom-in").click()
    before = zoom(page)
    reopen(page, "b.pdf")
    assert zoom(page) == before   # « 100 % » is the zoom of a new tab, and nothing is changed


def test_page_width_applies_to_the_next_document_not_to_the_one_shown(page):
    f.open_doc(page, f.words_pdf(), "a.pdf")
    open_view(page)
    view(page).get_by_role("combobox", name="Zoom à l'ouverture").select_option(label="Largeur de la page")
    page.wait_for_timeout(300)
    assert zoom(page) == 1   # the document shown keeps its zoom
    close_view(page)
    reopen(page, "b.pdf")
    width = page.evaluate("Editor.state.doc.pages[0].width")
    assert abs(zoom(page) - room(page)["w"] / width) < 0.01


def test_whole_page_shows_the_whole_first_page(page):
    page.evaluate("""() => fetch('/api/options/reglages', {method: 'PUT', headers: {'Content-Type': 'application/json',
      'X-Editor-Token': new URLSearchParams(location.hash.slice(1)).get('token')}, body: JSON.stringify({zoom_ouverture: 'page'})})""")
    page.reload()
    page.evaluate("Editor.ready")
    page.wait_for_function("Editor.reglage('zoom_ouverture') === 'page'")
    f.open_doc(page, f.words_pdf(), "a.pdf")
    page.wait_for_timeout(300)
    p = page.evaluate("Editor.state.doc.pages[0]")
    r = room(page)
    assert abs(zoom(page) - min(r["w"] / p["width"], r["h"] / p["height"])) < 0.01
    box = page.locator("#page-column .page-slot").first.bounding_box()
    viewer = page.locator("#viewer").bounding_box()
    assert box["height"] <= viewer["height"] and box["width"] <= viewer["width"]


def test_two_pages_side_by_side_at_the_opening(page):
    open_view(page)
    view(page).get_by_role("combobox", name="Affichage").select_option(label="Deux pages côte à côte")
    page.wait_for_function("Editor.reglage('affichage_ouverture') === 'deux'")
    close_view(page)
    f.open_doc(page, f.words_pdf(), "a.pdf")
    page.wait_for_function("""() => { const s = [...document.querySelectorAll('#page-column > .page-slot')];
      return s.length > 1 && s[0].offsetTop === s[1].offsetTop; }""")
    # a document of one page has no second page: with « 100 % », the zoom the two pages set does not
    # survive, the document opens at 100 % (defect B08)
    assert zoom(page) != 1
    page.evaluate("Editor.closeDocument()")
    f.open_doc(page, f.words_pdf(["seul"]), "seul.pdf")
    page.wait_for_timeout(300)
    assert page.locator("#btn-two-pages").is_disabled()
    assert zoom(page) == 1

"""Step 31, defect: the banner of a document that does not answer does not say that a text of
« Texte » still in progress will be lost.

The phrase « Les modifications non enregistrées seront perdues. » of #stuck-banner follows
``state.doc.modified`` alone (``updateStuck`` of app/static/core.js), what the engine had saved
as changed at the last refresh. A case of « Texte » typed and not validated lives in the page
only (step 21: the closing of the window and the opening of another document ask « Appliquer
le texte en attente ? » for it). « Fermer de force » reloads the page on a new engine, which
drops that case and its text; on a document without other change the banner says nothing of
that loss before the click, and the text is lost without a word.

Expected (recette 31, point 5, and the decision of fiche 31: the changes not saved of the
document killed are lost, and the banner says so before the click): with a text of « Texte »
typed and not validated, the banner shows « Les modifications non enregistrées seront
perdues. ».
"""

from __future__ import annotations

import sys

import pytest
from playwright.sync_api import expect

import test_e19_texte_reeditable as T
from test_e31_moteur import routes_package

BANNER = "#stuck-banner"
LOSS = "Les modifications non enregistrées seront perdues."
_SEND = """([path, body]) => {
  const token = new URLSearchParams(location.hash.slice(1)).get('token');
  fetch(path, {method: 'POST', headers: {'X-Editor-Token': token, 'Content-Type': 'application/json'},
               body: JSON.stringify(body)}).catch(() => {});
}"""


@pytest.fixture(scope="module")
def e31_routes(tmp_path_factory):
    folder = tmp_path_factory.mktemp("e31_routes_texte")
    name = routes_package(folder)
    sys.path.insert(0, str(folder))
    yield (name,)
    sys.path.remove(str(folder))


@pytest.fixture
def e31_page(make_server, make_page, e31_routes):
    page = make_page(make_server(route_packages=e31_routes))
    yield page
    page.evaluate(_SEND, ["/api/e31/release", {}])


def test_the_banner_says_that_a_text_in_progress_will_be_lost(e31_page, ui):
    page = e31_page
    T._open(page, ui)
    ui.command(page, "Texte").click()
    T._click_at(page, 0.3, 0.3)
    serial = page.locator(T.BLOCK).last.get_attribute("data-case")
    area = page.locator(f'{T.BLOCK}[data-case="{serial}"]').get_by_label(T.AREA)
    expect(area).to_be_visible()
    area.fill("Texte tapé, pas encore validé")
    # preconditions, read apart: the text is typed and kept by the page only; the engine has no
    # change; closing the window would ask for it (the gate of step 21)
    if area.evaluate("e => e.value") != "Texte tapé, pas encore validé":
        raise RuntimeError("precondition: the text was not typed")
    doc = page.evaluate("Editor.api('/api/document')")
    if not doc.get("open") or doc.get("modified"):
        raise RuntimeError(f"precondition: the document should be open and unchanged: {doc}")
    page.locator("#viewer").evaluate("() => document.activeElement.blur()")

    # the engine is held by a long computation, then a call of the user waits
    page.evaluate(_SEND, ["/api/e31/hold", {"seconds": 60}])
    page.wait_for_timeout(300)
    page.evaluate("void Editor.refresh().catch(() => {})")
    banner = page.locator(BANNER)
    expect(banner).to_be_visible(timeout=10000)
    if page.locator(f'{T.BLOCK}[data-case="{serial}"]').count() != 1:
        raise RuntimeError("precondition: the case of « Texte » is no longer open")
    expect(banner.get_by_text(LOSS, exact=True)).to_be_visible(timeout=2000)

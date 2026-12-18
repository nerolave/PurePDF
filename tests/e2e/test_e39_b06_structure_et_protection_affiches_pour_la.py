"""Step 39, closing ergonomics pass (tour 3): Structure and Protection, shown for the first time
after a document was opened while they were not shown, say that no document is open while
they read it.

Since step 39 (``sync`` of ``app/static/structure.js`` and ``app/static/protection.js``) a panel
not shown reads nothing, and draws nothing either when it held no revision (``held`` undefined).
So the panel keeps what it drew while no document was open (« Aucun document ouvert. »,
« Ouvrez un PDF pour régler son mot de passe... »). Shown afterwards, it asks its read without
drawing its placeholder (``load`` draws only once the reply comes): during the whole read the
panel tells the user that no document is open, with the document open on the page. At commit
1dab332 the read went at the opening, so a panel shown after the reply showed the document
at once.

Expected (recipe, points 4 and 5, « les mêmes panneaux montrent les mêmes contenus, plus
tôt »): while the read of the document open is under way, the panel never says that no
document is open (« Lecture de la structure… », « Lecture de la protection… », or the state
read). The read is held by the test so that the window can be seen; in use it lasts one read
of ``GET /api/structure`` (fonts, objects, bookmarks: the slow one) or of its protection.
"""

from __future__ import annotations

import pymupdf
import pytest
from playwright.sync_api import expect

HOLD = """(pattern) => {
  const fetch0 = window.fetch;
  const re = new RegExp(pattern);
  window.__hold = new Promise((r) => { window.__release = r; });
  window.fetch = function (input, init) {
    const url = String((input && input.url) || input);
    const reply = fetch0.apply(this, arguments);
    return re.test(new URL(url, location.href).pathname) ? reply.then((r) => window.__hold.then(() => r)) : reply;
  };
}"""

CASES = [
    ("Structure", "#panel-structure", "^/api/structure$", "Aucun document ouvert", "Caviardages en attente"),
    ("Protection", "#panel-protection", "^/api/structure/protection$", "Ouvrez un PDF", "État actuel"),
]


def _pdf(path) -> None:
    doc = pymupdf.open()
    p = doc.new_page(width=595, height=842)
    p.insert_text((72, 100), "Un document ouvert", fontsize=14)
    p.add_redact_annot(pymupdf.Rect(72, 300, 200, 320))
    doc.save(str(path))
    doc.close()


@pytest.mark.parametrize("task, panel, path, no_document, content", CASES, ids=["structure", "protection"])
def test_panel_shown_after_an_opening_never_says_no_document(page, ui, tmp_path, task, panel, path,
                                                              no_document, content):
    pdf = tmp_path / "ouvert.pdf"
    _pdf(pdf)
    ui.open_task(page, "Pages")
    page.evaluate("p => { window.__opened = Editor._openPath(p); }", str(pdf))
    ui.wait_open(page, "ouvert.pdf", 1)
    page.wait_for_function("() => Editor.callsAnswered().then(() => true)")
    # precondition: a document is open (the page, the engine)
    assert page.evaluate("Editor.api('/api/document').then(d => d.name)") == "ouvert.pdf"

    page.evaluate(HOLD, path)
    ui.open_task(page, task)
    page.wait_for_timeout(400)
    body = page.locator(panel)
    while_read = body.inner_text()
    page.locator(panel).screenshot(path=(
        "tmp/boucle/editeur-pdf-39/"
        f"t3-ergonomie/{task.lower()}_pendant_lecture.png"))
    page.evaluate("() => window.__release()")
    expect(body).to_contain_text(content)
    assert no_document not in while_read, (
        f"with ouvert.pdf open, the panel {task} said « {no_document} » while its read was under "
        f"way: {while_read[:200]!r}")

"""Step 50, « Tout créer » on the whole document (recette 50, points 5 to 7 and 9).

« Détecter les champs » then offers two scopes: « Tout créer » (the page shown, as before) and
« Tout créer sur le document », which detects the pages one by one with « Détection : page N
sur M » and « Arrêter », then creates every proposal in one step of the history. The detection
of each page is slowed down in the page (a wrapper of fetch) so that the progress, « Arrêter »,
a change of task and a change of the document during the detection can be seen; the server and
the engine are the real ones. B02: a change of task keeps the run, every other end says that no
field was created. Point 8 (the time of the creation) is measured in tests/test_e50_formprep.py.
"""

from __future__ import annotations

import re

from playwright.sync_api import expect

from fixtures import e50_pdfs

MODE = '[role=group][aria-label="Partie du formulaire"]'
FOUND = '[role=region][aria-label="Champs détectés"]'
PER_PAGE = e50_pdfs.PROPOSALS_PER_PAGE
PROGRESS = re.compile(r"^Détection : page [1-4] sur 4$")

SLOW_JS = """(ms) => {
  window.e50Calls = [];
  const real = window.fetch;
  window.fetch = async (url, init) => {
    const path = String(url);
    window.e50Calls.push(path);
    if (path.includes('/api/formprep/detect?page=')) await new Promise((r) => setTimeout(r, ms));
    return real(url, init);
  };
}"""


def _open(page, ui, pages=4, blank=(2,)):
    ui.open_bytes(page, "fiches.pdf", e50_pdfs.flat_pages(pages, blank=blank))
    ui.wait_open(page, "fiches.pdf", pages)
    ui.open_task(page, "Formulaire")
    page.locator(MODE).get_by_role("button", name="Préparer", exact=True).click()
    page.get_by_role("toolbar", name="Outils de préparation").get_by_role(
        "button", name="Détecter les champs", exact=True).click()
    expect(page.locator(FOUND)).to_contain_text("Page 1 : 9 propositions")


def _fields(page) -> list:
    return page.evaluate("async () => (await Editor.api('/api/formprep/fields')).fields")


def _everywhere(page):
    return page.locator(FOUND).get_by_role("button", name="Tout créer sur le document", exact=True)


def _wait_fields(page, n):
    for _ in range(100):
        if len(_fields(page)) == n:
            return
        page.wait_for_timeout(100)
    raise AssertionError(f"{len(_fields(page))} fields, {n} expected")


def test_point_5_two_scopes_and_the_page_scope_creates_the_page_shown_only(page, ui):
    _open(page, ui)
    scope = page.locator(FOUND).get_by_role("group", name="Portée de « Tout créer »")
    expect(scope.get_by_role("button", name="Tout créer", exact=True)).to_be_enabled()
    expect(scope.get_by_role("button", name="Tout créer sur le document", exact=True)).to_be_enabled()
    page.locator(FOUND).get_by_role("button", name="Tout créer", exact=True).click()
    _wait_fields(page, PER_PAGE)
    assert {f["page"] for f in _fields(page)} == {0}


def test_points_5_6_7_the_whole_document_in_one_step_with_progress_and_a_result(page, ui):
    _open(page, ui)
    page.evaluate(SLOW_JS, 600)
    _everywhere(page).click()
    progress = page.locator(FOUND).get_by_role("status")
    expect(progress).to_have_text(PROGRESS)
    # page_count is set at the opening: it proves nothing of the window during the detection;
    # a gesture handled meanwhile (a change of task) is proved by the test of B02 below
    expect(page.locator(FOUND).get_by_role("button", name="Arrêter", exact=True)).to_be_visible()
    expect(page.locator(".message.success").last).to_contain_text(
        f"{3 * PER_PAGE} champs créés sur 3 pages, 1 page sans champ.", timeout=15000)
    fields = _fields(page)
    assert len(fields) == 3 * PER_PAGE
    assert {f["page"] for f in fields} == {0, 1, 3}
    names = [f["name"] for f in fields]
    assert len(set(names)) == len(names), names
    # one detection per page, then one write
    calls = page.evaluate("window.e50Calls")
    assert [c.split("?")[1] for c in calls if "/api/formprep/detect" in c] == [f"page={n}" for n in range(4)]
    assert sum("/api/formprep/create-pages" in c for c in calls) == 1
    assert page.evaluate("Editor.state.doc.undo_label") == f"Créer {3 * PER_PAGE} champs sur 3 pages"
    # one Annuler takes them all back
    page.locator("#btn-undo").click()
    _wait_fields(page, 0)


def test_point_6_stop_before_the_end_creates_nothing(page, ui):
    _open(page, ui)
    page.evaluate(SLOW_JS, 400)
    revision = page.evaluate("Editor.state.doc.revision")
    _everywhere(page).click()
    expect(page.locator(FOUND).get_by_role("status")).to_have_text(PROGRESS)
    page.locator(FOUND).get_by_role("button", name="Arrêter", exact=True).click()
    expect(page.locator(".message").last).to_contain_text("Détection arrêtée : aucun champ n'a été créé.")
    page.wait_for_timeout(2000)
    assert _fields(page) == []
    assert page.evaluate("Editor.state.doc.revision") == revision
    assert not any("/api/formprep/create-pages" in c for c in page.evaluate("window.e50Calls"))
    expect(_everywhere(page)).to_be_enabled()


def test_point_6_a_document_changed_during_the_detection_creates_nothing(page, ui):
    _open(page, ui)
    page.evaluate(SLOW_JS, 400)
    _everywhere(page).click()
    expect(page.locator(FOUND).get_by_role("status")).to_have_text(PROGRESS)
    # another operation meanwhile: a field drawn on page 3 (the call « Préparer » makes for it)
    page.evaluate("""async () => {
      const token = (await Editor.api('/api/formprep/fields')).doc_token;
      await Editor.api('/api/formprep/create', {json: {page: 3, kind: 'text', rect: [400, 760, 560, 780],
        doc_token: token}});
      await Editor.refresh();
    }""")
    expect(page.locator(".message").last).to_contain_text(
        "Le document a changé pendant la détection\u00a0: aucun champ n'a été créé.", timeout=10000)
    page.wait_for_timeout(500)
    assert len(_fields(page)) == 1
    assert not any("/api/formprep/create-pages" in c for c in page.evaluate("window.e50Calls"))


def test_b02_a_change_of_task_during_the_detection_keeps_the_run_and_creates_at_its_end(page, ui):
    """B02: the window stays usable during the detection: « Pages » is shown while it runs, and
    back in « Formulaire » the run is still there, in « Préparer », and creates at its end."""
    _open(page, ui)
    page.evaluate(SLOW_JS, 600)
    _everywhere(page).click()
    expect(page.locator(FOUND).get_by_role("status")).to_have_text(PROGRESS)
    ui.open_task(page, "Pages")
    assert page.evaluate("Editor.currentTask()") != "formulaire"
    ui.open_task(page, "Formulaire")
    expect(page.locator(MODE).get_by_role("button", name="Préparer", exact=True)).to_have_attribute(
        "aria-pressed", "true")
    expect(page.locator(FOUND).get_by_role("status")).to_have_text(PROGRESS)
    expect(page.locator(".message.success").last).to_contain_text(
        f"{3 * PER_PAGE} champs créés sur 3 pages, 1 page sans champ.", timeout=15000)
    assert len(_fields(page)) == 3 * PER_PAGE


def _stopped(page, ui, gesture, said):
    _open(page, ui)
    page.evaluate(SLOW_JS, 400)
    _everywhere(page).click()
    expect(page.locator(FOUND).get_by_role("status")).to_have_text(PROGRESS)
    gesture()
    # among the messages, not only the last: the opening of another file says its own after
    expect(page.locator(".message", has_text=said)).to_have_count(1, timeout=10000)
    page.wait_for_timeout(2500)
    assert not any("/api/formprep/create-pages" in c for c in page.evaluate("window.e50Calls"))
    return _fields(page)


def test_b02_remplir_during_the_detection_says_nothing_was_created(page, ui):
    fields = _stopped(page, ui, lambda: page.locator(MODE).get_by_role("button", name="Remplir", exact=True).click(),
                      "Détection arrêtée par le passage à « Remplir »\u00a0: aucun champ n'a été créé.")
    assert fields == []


def test_b02_escape_during_the_detection_says_nothing_was_created(page, ui):
    def escape():
        # out of any input, as the rule of the keys of « Préparer » asks
        page.evaluate("document.activeElement && document.activeElement.blur()")
        page.keyboard.press("Escape")
    assert _stopped(page, ui, escape, "Détection arrêtée : aucun champ n'a été créé.") == []


def test_b02_another_document_opened_during_the_detection_says_nothing_was_created(page, ui):
    def other():
        ui.open_bytes(page, "autre.pdf", e50_pdfs.flat_pages(2, blank=()))
        ui.wait_open(page, "autre.pdf", 2)
    assert _stopped(page, ui, other, "aucun champ n'a été créé.") == []


def test_b03_a_page_filled_before_is_told_apart_never_without_field(page, ui):
    """B03: « Tout créer » on page 1, then on the document: page 1 carries its fields, only page 3
    is blank; the result tells page 1 « déjà remplie » and one page only « sans champ »."""
    _open(page, ui)
    page.locator(FOUND).get_by_role("button", name="Tout créer", exact=True).click()
    _wait_fields(page, PER_PAGE)
    _everywhere(page).click()
    expect(page.locator(".message.success").last).to_contain_text(
        f"{2 * PER_PAGE} champs créés sur 2 pages, 1 page déjà remplie, 1 page sans champ.", timeout=15000)
    assert len(_fields(page)) == 3 * PER_PAGE

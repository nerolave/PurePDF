"""Step 39, points 4 to 8 of the recipe: the page reads only for the panel shown.

Every request of the page is counted by ``page.on("request")``, gesture by gesture (one
revision each). A panel is shown while its task is the current one of the rail and the panel
is open. Proved here, through the real chain (page, server, engine):

* not shown (another task, or its task with the panel closed), Structure, Protection and
  Formulaire ask nothing after an operation, an undo or a save (points 4 to 6);
* the moment a panel becomes shown it reads the current revision, and never shows the state of
  a former one: neither its former content, nor the reply of a former request that comes late;
* shown, it reads again at each revision (« Remplir » and « Préparer » for Formulaire);
* ``GET /api/overlay/fields`` leaves once per revision, a field written on the page included
  (point 7);
* the two badges of the rail stay right at each revision, the panels not shown (point 8);
* the passwords typed in Protection go at each revision, the panel shown or not (point 5).
"""

from __future__ import annotations

import itertools
from urllib.parse import urlparse

import pymupdf
import pytest
from playwright.sync_api import expect
from volet_droit import toggle_panel

STRUCTURE = "/api/structure"
PROTECTION = "/api/structure/protection"
FORMPREP = "/api/formprep/fields"
FIELDS = "/api/overlay/fields"
PANELS = (STRUCTURE, PROTECTION, FORMPREP)
SENTINEL = "/e39-sentinel/"
_ticks = itertools.count()


def _pdf(path) -> None:
    """Two pages: a text field and a pending redaction zone on each."""
    doc = pymupdf.open()
    for number, name in ((1, "Nom"), (2, "Ville")):
        p = doc.new_page(width=595, height=842)
        p.insert_text((72, 100), f"Page {number} du formulaire", fontsize=14)
        widget = pymupdf.Widget()
        widget.field_type = pymupdf.PDF_WIDGET_TYPE_TEXT
        widget.field_name = name
        widget.rect = pymupdf.Rect(72, 200, 300, 224)
        p.add_widget(widget)
        p.add_redact_annot(pymupdf.Rect(72, 300, 200, 320))
    doc.save(str(path))
    doc.close()


class Requests:
    """The paths the page asked, since the last ``take``."""

    def __init__(self, page):
        self.page = page
        self.paths: list[str] = []
        page.on("request", lambda r: self.paths.append(urlparse(r.url).path))

    def settle(self) -> None:
        """Wait until every call of the page has its reply, then until each request it made
        has reached this list (a sentinel request asked last is seen)."""
        self.page.wait_for_function("() => Editor.callsAnswered().then(() => true)")
        tick = f"{SENTINEL}{next(_ticks)}"
        with self.page.expect_request(lambda r: urlparse(r.url).path == tick):
            self.page.evaluate("(t) => { fetch(t).catch(() => {}); }", tick)

    def take(self) -> list[str]:
        self.settle()
        out = [p for p in self.paths if not p.startswith(SENTINEL)]
        self.paths.clear()
        return out


def _revision(page) -> int:
    return page.evaluate("Editor.state.doc.revision")


def _gesture(page, log: Requests, act) -> list[str]:
    """Run `act` (one gesture that changes the revision), wait for the new revision, and give
    the requests it made."""
    log.take()
    before = _revision(page)
    act()
    page.wait_for_function("(r) => Editor.state.doc && Editor.state.doc.revision !== r", arg=before)
    return log.take()


def _open(page, ui, tmp_path) -> Requests:
    path = tmp_path / "formulaire.pdf"
    _pdf(path)
    log = Requests(page)
    page.evaluate("p => { window.__opened = Editor._openPath(p); }", str(path))
    ui.wait_open(page, "formulaire.pdf", 2)
    ui.open_task(page, "Pages")
    log.take()
    return log


def _rotate(page, ui):
    return lambda: ui.command(page, "Tourner à droite").click()


def _undo(page):
    return lambda: page.locator("#btn-undo").click()


def _redo(page):
    return lambda: page.locator("#btn-redo").click()


def _save(page):
    def act():
        page.locator("#page-image").click(position={"x": 5, "y": 5})
        page.keyboard.press("Control+s")
    return act


def _badge(page, task: str):
    return page.locator(f'#rail button[data-task="{task}"] .n')


def _close_panel(page):
    toggle_panel(page)
    expect(page.locator("#app-frame")).to_have_attribute("data-volet", "ferme")


def _panel_reads(paths: list[str]) -> list[str]:
    return [p for p in paths if p in PANELS]


def test_panels_not_shown_ask_nothing(page, ui, tmp_path):
    log = _open(page, ui, tmp_path)
    seen = {}
    seen["rotation"] = _gesture(page, log, _rotate(page, ui))
    seen["enregistrement"] = _gesture(page, log, _save(page))
    seen["annulation"] = _gesture(page, log, _undo(page))
    seen["rétablissement"] = _gesture(page, log, _redo(page))
    # each task of a panel chosen, the panel then closed: still not shown
    for task in ("Structure", "Protection", "Formulaire"):
        ui.open_task(page, task)
        _close_panel(page)
        seen[f"{task}, volet fermé, annulation"] = _gesture(page, log, _undo(page))
        seen[f"{task}, volet fermé, rétablissement"] = _gesture(page, log, _redo(page))
        toggle_panel(page)
        ui.open_task(page, "Pages")
        log.take()
    asked = {k: _panel_reads(v) for k, v in seen.items() if _panel_reads(v)}
    fields = {k: v.count(FIELDS) for k, v in seen.items() if v.count(FIELDS) != 1}
    assert asked == {} and fields == {}, (
        f"panels not shown read after a gesture: {asked}; GET {FIELDS} not once per revision: {fields}")


@pytest.mark.parametrize("task,path,panel", [
    ("Structure", STRUCTURE, "#panel-structure"),
    ("Protection", PROTECTION, "#panel-protection"),
    ("Formulaire", FORMPREP, "#panel-form"),
])
def test_panel_shown_reads_the_current_revision_at_once_then_at_each(page, ui, tmp_path, task, path, panel):
    log = _open(page, ui, tmp_path)
    _gesture(page, log, _rotate(page, ui))
    current = _revision(page)
    log.take()
    ui.open_task(page, task)
    shown = log.take()
    # shown: it reads now, the revision current (the engine answers the one it holds)
    assert shown.count(path) == 1, f"{task} shown: {shown}"
    if path != FORMPREP:
        assert page.evaluate("(p) => Editor.api(p).then(d => d.revision)", path) == current
    log.take()
    # shown: one reading per revision, as before the step
    for name, act in (("annulation", _undo(page)), ("rétablissement", _redo(page))):
        paths = _gesture(page, log, act)
        assert paths.count(path) == 1 and paths.count(FIELDS) == 1, f"{task} shown, {name}: {paths}"
    # closed then opened again: read once more at the opening, only if the revision changed
    _close_panel(page)
    paths = _gesture(page, log, _undo(page))
    assert path not in paths, paths
    toggle_panel(page)
    paths = log.take()
    assert paths.count(path) == 1, f"{task} opened again after an undo: {paths}"
    expect(page.locator(panel)).to_be_visible()


def test_formulaire_prepare_reads_at_each_revision(page, ui, tmp_path):
    log = _open(page, ui, tmp_path)
    ui.open_task(page, "Formulaire")
    page.locator("#side").get_by_role("button", name="Préparer", exact=True).click()
    expect(page.locator("#app-frame")).to_have_attribute("data-formulaire", "preparer")
    # the panel closed in « Préparer »: its fields stay drawn on the page, they follow the document
    _close_panel(page)
    paths = _gesture(page, log, _rotate_by_api(page))
    assert paths.count(FORMPREP) == 1 and paths.count(FIELDS) == 1, paths


def _rotate_by_api(page):
    # the command « Tourner à droite » would leave the task Formulaire (and « Préparer »)
    return lambda: page.evaluate(
        "Editor.api('/api/pages/rotate', {json: {pages: [0], delta: 90}}).then(() => Editor.refresh())")


def test_former_content_and_late_reply_never_shown(page, ui, tmp_path):
    log = _open(page, ui, tmp_path)
    # the replies of GET /api/structure are held until the test lets them go
    page.evaluate("""() => {
      const fetch0 = window.fetch;
      window.fetch = function (input, init) {
        const url = String((input && input.url) || input);
        const reply = fetch0.apply(this, arguments);
        const hold = window.__e39Hold;
        return /\\/api\\/structure(\\?|$)/.test(url) && hold ? reply.then((r) => hold.then(() => r)) : reply;
      };
      window.__e39Pages = new Set();
      new MutationObserver(() => {
        for (const li of document.querySelectorAll('#panel-structure li.red')) window.__e39Pages.add(li.dataset.page);
      }).observe(document.getElementById('panel-structure'), {subtree: true, childList: true});
    }""")
    ui.open_task(page, "Structure")
    expect(page.locator("#panel-structure li.red")).to_have_count(2)
    # a reading of revision R1 left without its reply: asked at the showing, the panel left at once
    ui.open_task(page, "Pages")
    _gesture(page, log, _rotate(page, ui))
    page.evaluate("() => { window.__e39Hold = new Promise((r) => { window.__e39Release = r; }); }")
    log.take()
    with page.expect_request(lambda r: urlparse(r.url).path == STRUCTURE):
        ui.open_task(page, "Structure")
    ui.open_task(page, "Pages")
    page.evaluate("() => Editor.api('/api/structure/redactions/remove', {json: {page: 1, revision: Editor.state.doc.revision}})"
                  ".then(() => Editor.refresh())")
    page.wait_for_function("() => document.querySelector('#rail button[data-task=\"structure\"] .n').textContent === '1'")
    # the panel, not shown, holds nothing of the former revision; the late reply comes now
    page.evaluate("() => { window.__e39Pages.clear(); window.__e39Release(); window.__e39Hold = null; }")
    log.take()
    assert page.locator("#panel-structure li.red").count() == 0
    ui.open_task(page, "Structure")
    expect(page.locator("#panel-structure li.red")).to_have_count(1)
    assert page.evaluate("[...window.__e39Pages]") == ["0"], "a former revision was shown"


def test_badges_right_with_the_panels_not_shown(page, ui, tmp_path):
    log = _open(page, ui, tmp_path)
    expect(_badge(page, "structure")).to_have_text("2")
    expect(_badge(page, "formulaire")).to_have_text("2")

    def delete_page_2():
        page.locator(".thumb").nth(1).click()
        page.get_by_role("button", name="Supprimer", exact=True).click()
    paths = _gesture(page, log, delete_page_2)
    expect(_badge(page, "structure")).to_have_text("1")
    expect(_badge(page, "formulaire")).to_have_text("1")
    assert _panel_reads(paths) == [], paths
    paths = _gesture(page, log, _undo(page))
    expect(_badge(page, "structure")).to_have_text("2")
    expect(_badge(page, "formulaire")).to_have_text("2")
    assert _panel_reads(paths) == [] and paths.count(FIELDS) == 1, paths


def test_a_field_written_on_the_page_reads_the_fields_once(page, ui, tmp_path):
    log = _open(page, ui, tmp_path)
    control = page.locator("#form-layer input[type=text]").first
    expect(control).to_be_visible()

    def write():
        control.fill("Jeanne")
        control.press("Tab")
    paths = _gesture(page, log, write)
    page.wait_for_function("Editor.state.doc.undo_label === 'Remplissage d\\'un champ'")
    paths += log.take()
    assert paths.count(FIELDS) == 1 and _panel_reads(paths) == [], paths
    expect(page.locator("#form-layer input[type=text]").first).to_have_value("Jeanne")


_VALUES = "() => Array.from(document.querySelectorAll('input')).map(e => e.value)"
SECRET = "Secr3t-E39"


@pytest.mark.parametrize("shown", [True, False])
def test_passwords_typed_go_at_each_revision(page, ui, tmp_path, shown):
    log = _open(page, ui, tmp_path)
    ui.open_task(page, "Protection")
    side = page.locator("#panel-protection")
    side.get_by_label("Nouveau", exact=True).check()
    page.locator("#protection-open-password").fill(SECRET)
    page.locator("#protection-open-confirm").fill(SECRET)
    assert SECRET in page.evaluate(_VALUES)
    if not shown:
        ui.open_task(page, "Pages")
    _gesture(page, log, _rotate_by_api(page))
    held = [v for v in page.evaluate(_VALUES) if SECRET in v]
    assert held == [], f"password kept after a revision (panel shown: {shown})"

"""Step 47, B05: « Enregistrer » during the conversion of a scan is followed by the warning
« Conversion en cours : attendez sa fin ou arrêtez-la avant de modifier le document. », which does
not appear without recents.js.

recents.js told the server of the file saved (POST /api/recents/open), of the tabs of the window
(POST /api/recents/session) and checked a file of the list (POST /api/recents/check) through
Editor.api. Those routes are not in KEEPS_DOC of core.js, so each call passed for a change of the
document: the question of an input in progress, the guards ``before`` of the modules (scanedit.js
holds any change while a conversion runs, with its warning), the counter that undo and redo wait
for. None of these calls changes the document.

Cases:
* Ctrl+S during the conversion of a scan of three pages (the case found by the validator);
* the session told (the host page at a change of its tabs) during the same conversion;
* the session told while a text is typed with « Texte », as when a file opens from the list in
  another tab of the window; the tabs of the window are simulated by ``Editor.tabs.list`` (the
  browser has no window, so onglets.js does nothing there);
* a session call refused once by the network is sent again at the next change, the store never
  keeps a session that is not the one of the tabs.

In the two cases of a conversion, the conversion is held before its first page until the verdict
is read (``held_conversion``), and that it still runs after the gesture is a precondition read
apart, in the engine and on the page: a conversion ended too soon would prove nothing.

Expected (recette 47, point 10, « Ne rien casser », and points 1 and 7): no warning of a change
held, no question, the typed text kept, the store told.
"""

from __future__ import annotations

import threading
import time

import pymupdf
import pytest
from playwright.sync_api import expect

import test_e09_captures_aide as aide
from app.engine import ocr, scanedit
from app.routes import recents
from fixtures import e05_pdfs, e35_pdfs
from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401 - autouse: never the real folder of the preferences

HELD = "Conversion en cours\u00a0: attendez sa fin ou arrêtez-la avant de modifier le document."
TEXT = "Bonjour saisie"


def three_scans() -> bytes:
    out = pymupdf.open()
    for scan in (e35_pdfs.letter(200), e35_pdfs.invoice(200), e35_pdfs.letter(200)):
        out.insert_pdf(pymupdf.open("pdf", scan.data))
    return out.tobytes()


@pytest.fixture
def held_conversion(monkeypatch):
    """The conversion waits before its first page until the test releases it (B09 of the review):
    the gesture of the test is then made while it surely runs, without a fixed wait. The hold is
    bounded (60 s) and gives way at once to « Arrêter »."""
    hold = threading.Event()
    real = scanedit._convert_page

    def held(page, tessdata_fn, cancelled, source):
        deadline = time.monotonic() + 60
        while not hold.wait(0.05) and not cancelled() and time.monotonic() < deadline:
            pass
        return real(page, tessdata_fn, cancelled, source)

    monkeypatch.setattr(scanedit, "_convert_page", held)
    yield hold
    hold.set()


def _still_running(page, status) -> None:
    """Precondition read apart from the verdict: the conversion still runs after the gesture, in
    the engine and on the page."""
    assert scanedit.progress()["state"] == "running", \
        f"precondition: the conversion ended before the gesture was judged: {scanedit.progress()['state']}"
    assert status.is_visible(), "precondition: the page no longer shows the conversion running"


@pytest.fixture
def scan_page(monkeypatch, make_page, server, held_conversion):
    found = e05_pdfs.tessdata_dir()
    assert found is not None, "no tessdata folder with fra and eng above tests/"
    monkeypatch.setenv(ocr.ENV, str(found))
    page = make_page(server)
    yield page
    held_conversion.set()
    # the conversion runs in the engine of the process: stopped here, it never holds the next test
    if page.locator("#scanedit-status").is_visible():
        page.get_by_role("button", name="Arrêter", exact=True).click()
    expect(page.locator("#scanedit-status")).to_be_hidden(timeout=60000)


def _converting(page, ui, tmp_path):
    """A scan of three pages opened from its path, a page turned, its conversion running."""
    pdf = tmp_path / "trois.pdf"
    pdf.write_bytes(three_scans())
    page.evaluate("p => Editor._openPath(p)", str(pdf))
    ui.wait_open(page, "trois.pdf", 3)
    page.wait_for_function("document.getElementById('page-image').complete")
    assert page.evaluate("Editor.state.doc.path") == str(pdf)  # precondition: a file of the disk
    page.evaluate("Editor.api('/api/pages/rotate', {json: {pages: [2], delta: 90}}).then(() => Editor.refresh())")
    page.wait_for_function("Editor.state.doc && Editor.state.doc.modified")  # a change to save

    ui.open_task(page, "Corriger")
    page.get_by_role("button", name="Rendre le texte modifiable", exact=True).click()
    dialog = page.locator("#scanedit-dialog")
    dialog.get_by_role("radio", name="Toutes les pages scannées (3)").check()
    dialog.get_by_role("button", name="Rendre le texte modifiable", exact=True).click()
    status = page.locator("#scanedit-status")
    expect(status).to_be_visible()  # precondition: the conversion runs
    assert page.locator(".message.warning").filter(has_text="Conversion en cours").count() == 0
    return pdf, status


def _tabs(page, paths):
    """The tabs of the window as the host would list them, then the event onglets.js sends."""
    page.evaluate("""(paths) => {
        Editor.tabs = Object.assign(Editor.tabs || {}, {list: () => paths.map((p) => ({open: true, path: p}))});
        window.dispatchEvent(new Event("editor-tabs-change"));
    }""", paths)


def _session_is(page, paths, wait=10):
    """Polled by the page (a sleep of Python would hold the routes and the events of Playwright)."""
    deadline = time.monotonic() + wait
    while recents.read()["session"] != paths:
        if time.monotonic() > deadline:
            return False
        page.wait_for_timeout(50)
    return True


def test_saving_during_a_conversion_shows_no_warning_of_a_change_held(scan_page, ui, tmp_path):
    page = scan_page
    pdf, status = _converting(page, ui, tmp_path)

    page.locator("#btn-save-menu").click()
    page.locator("#btn-save").click()
    expect(page.locator(".message.success").filter(has_text="Document enregistré")).to_have_count(1)
    page.wait_for_timeout(1000)  # the calls of the page after the save are done
    _still_running(page, status)
    held = page.locator(".message.warning").filter(has_text="Conversion en cours").all_text_contents()
    assert held == [], f"after « Enregistrer » during the conversion, the page warns of a change held: {held}"
    assert recents.read()["recents"][0]["path"] == str(pdf)  # the file saved is told


def test_the_session_told_during_a_conversion_is_no_change_held(scan_page, ui, tmp_path):
    page = scan_page
    pdf, status = _converting(page, ui, tmp_path)
    other = tmp_path / "autre.pdf"
    other.write_bytes(b"%PDF-1.4\n")

    _tabs(page, [str(pdf), str(other)])
    told = _session_is(page, [str(pdf), str(other)])
    page.wait_for_timeout(300)  # a warning held would follow the call at once
    _still_running(page, status)
    held = page.locator(".message.warning").filter(has_text="Conversion en cours").all_text_contents()
    assert held == [], f"the session told during the conversion warns of a change held: {held}"
    assert told, f"the session of the tabs is not told: {recents.read()['session']}"


def test_the_session_told_while_a_text_is_typed_asks_nothing_and_keeps_the_text(page, ui, tmp_path):
    questions = []

    def refuse(dialog):
        questions.append(dialog.message)
        dialog.dismiss()

    page.on("dialog", refuse)
    pdf = tmp_path / "atelier.pdf"
    pdf.write_bytes(aide.atelier_pdf())
    page.evaluate("p => Editor._openPath(p)", str(pdf))
    ui.wait_open(page, "atelier.pdf", 6)
    page.wait_for_function("document.getElementById('page-image').complete")
    assert _session_is(page, [str(pdf)])  # precondition: the session of the launch holds the file
    ui.click_command(page, "Texte")
    expect(page.locator("#tool-pill")).to_be_visible()
    box = page.locator("#page-image").bounding_box()
    page.mouse.click(box["x"] + box["width"] * 300 / 595, box["y"] + box["height"] * 500 / 842)
    area = page.locator(".e03-block .e27-input")
    expect(area).to_be_visible()
    page.keyboard.type(TEXT)
    expect(area).to_have_js_property("value", TEXT)  # precondition: a text typed, not validated
    revision = page.evaluate("Editor.state.doc.revision")

    other = tmp_path / "ouvert depuis la liste.pdf"
    other.write_bytes(b"%PDF-1.4\n")
    _tabs(page, [str(pdf), str(other)])  # a file opened from the list in another tab
    told = _session_is(page, [str(pdf), str(other)])
    page.wait_for_timeout(300)
    assert questions == [], f"the session told asks a question: {questions}"
    expect(area).to_have_js_property("value", TEXT)
    assert page.evaluate("Editor.state.doc.revision") == revision, "the typed text was written by the call"
    assert told, f"the session of the tabs is not told: {recents.read()['session']}"
    assert page.locator(".message.error, .message.warning").count() == 0, \
        page.locator(".message.error, .message.warning").all_text_contents()


def test_a_session_call_lost_is_sent_again_at_the_next_change(page, ui, tmp_path):
    pdf = tmp_path / "un.pdf"
    pdf.write_bytes(aide.atelier_pdf())
    page.evaluate("p => Editor._openPath(p)", str(pdf))
    ui.wait_open(page, "un.pdf", 6)
    assert _session_is(page, [str(pdf)])  # precondition
    other = tmp_path / "deux.pdf"
    other.write_bytes(b"%PDF-1.4\n")

    lost = []

    def lose_once(route):
        if not lost:
            lost.append(route.request.url)
            route.abort()
        else:
            route.continue_()

    page.route("**/api/recents/session", lose_once)
    _tabs(page, [str(pdf), str(other)])
    deadline = time.monotonic() + 5
    while not lost:
        assert time.monotonic() < deadline, "precondition: the session call never left"
        page.wait_for_timeout(50)
    page.wait_for_timeout(300)
    assert recents.read()["session"] == [str(pdf)]  # precondition: the call was lost

    page.evaluate("window.dispatchEvent(new Event('editor-tabs-change'))")  # the next change, same tabs
    assert _session_is(page, [str(pdf), str(other)]), \
        f"the lost session call is never sent again: {recents.read()['session']}"


def test_the_session_told_while_a_word_is_typed_in_corriger_le_texte_asks_nothing(page, ui, tmp_path):
    """The same gesture while the field of « Corriger le texte » holds a typed text (the view of
    the word, which the calls that change the document ask first, mayChangeDocument of core.js)."""
    from test_e10_saisie import TYPED, _chosen_word

    questions = []
    field = _chosen_word(page, ui, questions, accept=False)  # preconditions read inside
    revision = page.evaluate("Editor.state.doc.revision")
    first = tmp_path / "premier.pdf"
    other = tmp_path / "ouvert depuis la liste.pdf"
    for made in (first, other):
        made.write_bytes(b"%PDF-1.4\n")
    _tabs(page, [str(first), str(other)])  # a file opened from the list in another tab
    told = _session_is(page, [str(first), str(other)])
    page.wait_for_timeout(300)
    assert questions == [], f"the session told asks a question: {questions}"
    expect(field).to_have_value(TYPED)
    assert page.evaluate("Editor.state.doc.revision") == revision
    assert told, f"the session of the tabs is not told: {recents.read()['session']}"

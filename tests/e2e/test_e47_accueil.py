"""Step 47, the frozen negative control: the home screen, point by point of recettes/47.md.

Chromium on the real server (no window). Each test names the point of the recipe it holds. The
store goes to the folder of the test (fixture _preferences_file of tests/e2e/conftest.py), never
the one of the user. The PDF are built by PyMuPDF; a share that does not answer is simulated by
replacing the probe of app/routes/recents.py (the server runs in the process of the test), never
by an address of the network. The points that need the real window (the native title, the
session in its tabs, two tabs of one window) are in test_e47_fenetre_reelle.py.
"""

from __future__ import annotations

import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import httpx
import pytest
from playwright.sync_api import expect

from fixtures import e01_pdfs
from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401 - autouse: never the real folder of the preferences

ROWS = "#rc-home .rc-row"


@pytest.fixture
def pdfs(tmp_path):
    folder = tmp_path / "dossier client"
    folder.mkdir()
    made = {}
    for name in ("alpha.pdf", "beta.pdf", "gamma.pdf"):
        (folder / name).write_bytes(e01_pdfs.simple_pdf())
        made[name] = folder / name
    return made


@pytest.fixture
def many(tmp_path):
    folder = tmp_path / "beaucoup"
    folder.mkdir()
    made = []
    for i in range(24):
        target = folder / f"doc {i:02d}.pdf"
        target.write_bytes(e01_pdfs.simple_pdf())
        made.append(target)
    return made


def open_then_close(page, ui, path, listed=True):
    page.evaluate("p => Editor._openPath(p)", str(path))
    ui.wait_open(page, path.name, 1)
    page.evaluate("Editor.closeDocument()")
    expect(page.locator("#empty-state")).to_be_visible()
    if listed:  # the list as the store has it after this opening (the calls of the page are done)
        expect(page.locator("#rc-home .rc-list[aria-labelledby=rc-title-recents] .rc-name").first).to_have_text(path.name)


def names(page):
    return page.locator(ROWS + " .rc-name").all_text_contents()


def store_of(preferences_file):
    return json.loads((preferences_file.parent / "recents.json").read_text(encoding="utf-8"))


def call(server, route, body=None):
    method = "GET" if body is None else "POST"
    reply = httpx.request(method, server.url + "/api/recents" + route, json=body, timeout=20,
                          headers=server.headers())
    assert reply.status_code == 200, reply.text
    return reply.json()


# ---- point 1: the list of the last PDF, most recent first, a click or Entrée reopens -------------

def test_point_1_empty_screen_without_history_shows_only_its_buttons(page):
    expect(page.locator("#empty-state")).to_be_visible()
    expect(page.locator("#rc-home")).to_have_count(1)
    expect(page.locator("#rc-home")).to_be_hidden()
    expect(page.locator(ROWS)).to_have_count(0)
    expect(page.get_by_role("button", name="Ouvrir un PDF")).to_be_visible()


def test_point_1_files_opened_are_listed_and_one_click_reopens(page, ui, pdfs, _preferences_file):
    open_then_close(page, ui, pdfs["alpha.pdf"])
    open_then_close(page, ui, pdfs["beta.pdf"])
    rows = page.locator(ROWS)
    expect(rows).to_have_count(2)
    assert names(page) == ["beta.pdf", "alpha.pdf"]
    expect(page.locator("#rc-title-recents")).to_have_text("Récents")
    first = rows.nth(0)
    expect(first.locator(".rc-folder")).to_have_text(str(pdfs["beta.pdf"].parent))
    expect(first.locator(".rc-date")).to_have_text("aujourd'hui")
    page.get_by_role("button", name="Ouvrir alpha.pdf, dossier " + str(pdfs["alpha.pdf"].parent)
                     + ", ouvert aujourd'hui").click()
    ui.wait_open(page, "alpha.pdf", 1)
    expect(page.locator("#empty-state")).to_be_hidden()
    assert page.evaluate("Editor.state.doc.path") == str(pdfs["alpha.pdf"])
    # opened again: first of the list at the next empty screen
    page.evaluate("Editor.closeDocument()")
    expect(rows).to_have_count(2)
    expect(rows.locator(".rc-name")).to_have_text(["alpha.pdf", "beta.pdf"])
    stored = store_of(_preferences_file)
    assert [e["path"] for e in stored["recents"]] == [str(pdfs["alpha.pdf"]), str(pdfs["beta.pdf"])]
    assert all(set(e) == {"path", "opened", "pinned"} for e in stored["recents"])


def test_point_1_a_file_saved_under_a_new_name_is_listed(page, ui, pdfs, tmp_path):
    page.evaluate("p => Editor._openPath(p)", str(pdfs["alpha.pdf"]))
    ui.wait_open(page, "alpha.pdf", 1)
    target = tmp_path / "copie enregistree.pdf"
    page.evaluate("""p => Editor.api('/api/document/save', {json: {path: p}}).then(() => Editor.refresh())""",
                  str(target))
    expect(page.locator("#doc-name")).to_have_text(target.name)
    page.evaluate("Editor.closeDocument()")
    expect(page.locator(ROWS + " .rc-name")).to_have_text([target.name, "alpha.pdf"])


def test_point_1_the_list_holds_twenty_files(page, server, many):
    for path in many[:22]:
        call(server, "/open", {"path": str(path)})
    page.evaluate("Editor.recents.refresh()")
    expect(page.locator(ROWS)).to_have_count(20)
    assert names(page) == [p.name for p in reversed(many[2:22])]


def test_point_1_keyboard_tab_reaches_enter_opens_delete_removes(page, ui, pdfs):
    for name in ("alpha.pdf", "beta.pdf", "gamma.pdf"):
        open_then_close(page, ui, pdfs[name])
    page.locator("#btn-new-empty").focus()
    page.keyboard.press("Tab")
    first = page.locator(ROWS).nth(0).locator(".rc-open")
    # the first stop after the two buttons is the list (« Effacer la liste » then the first row)
    expect(page.locator("#rc-clear")).to_be_focused()
    page.keyboard.press("Tab")
    expect(first).to_be_focused()
    assert page.evaluate("getComputedStyle(document.activeElement).outlineStyle") != "none"
    # point 2: Suppr removes the row that has the focus; the focus goes to the row in its place
    page.keyboard.press("Delete")
    expect(page.locator(ROWS + " .rc-name")).to_have_text(["beta.pdf", "alpha.pdf"])
    expect(page.locator(ROWS).nth(0).locator(".rc-open")).to_be_focused()
    page.keyboard.press("Tab")
    expect(page.get_by_role("button", name="Épingler beta.pdf")).to_be_focused()
    page.keyboard.press("Tab")
    expect(page.get_by_role("button", name="Retirer beta.pdf de la liste")).to_be_focused()
    page.keyboard.press("Tab")
    expect(page.locator(ROWS).nth(1).locator(".rc-open")).to_be_focused()
    page.keyboard.press("Enter")
    ui.wait_open(page, "alpha.pdf", 1)
    expect(page.locator("#empty-state")).to_be_hidden()


def test_point_1_a_pdf_given_without_a_path_is_not_remembered(page, ui, _preferences_file):
    ui.open_bytes(page, "depose.pdf", e01_pdfs.simple_pdf())
    ui.wait_open(page, "depose.pdf", 1)
    page.evaluate("Editor.closeDocument()")
    expect(page.locator("#empty-state")).to_be_visible()
    page.evaluate("Editor.recents.refresh()")
    expect(page.locator("#rc-home")).to_have_count(1)
    expect(page.locator(ROWS)).to_have_count(0)
    assert store_of(_preferences_file)["recents"] == []


def test_point_1_dates_are_said_in_french(page):
    said = page.evaluate("""() => {
      const now = "2026-11-29T10:00:00";
      return ["2026-11-29T00:01:00", "2026-11-28T23:59:00", "2026-11-27T08:00:00", "2026-01-05T08:00:00",
              "2025-12-31T08:00:00"].map((d) => Editor.recents.dateText(d, now));
    }""")
    assert said == ["aujourd'hui", "hier", "27/11", "05/01", "31/12/2025"]


# ---- point 2: « Retirer », « Effacer la liste » -----------------------------------------------

def test_point_2_remove_takes_one_row_off_and_leaves_the_file(page, ui, pdfs):
    open_then_close(page, ui, pdfs["alpha.pdf"])
    open_then_close(page, ui, pdfs["beta.pdf"])
    page.get_by_role("button", name="Retirer beta.pdf de la liste").click()
    expect(page.locator(ROWS + " .rc-name")).to_have_text(["alpha.pdf"])
    assert pdfs["beta.pdf"].exists()
    page.get_by_role("button", name="Retirer alpha.pdf de la liste").click()
    expect(page.locator(ROWS)).to_have_count(0)
    expect(page.locator("#rc-home")).to_be_hidden()


def test_point_2_clear_asks_once_and_keeps_the_pinned(page, ui, pdfs):
    for name in ("alpha.pdf", "beta.pdf", "gamma.pdf"):
        open_then_close(page, ui, pdfs[name])
    page.get_by_role("button", name="Épingler alpha.pdf").click()
    expect(page.get_by_role("list", name="Épinglés").locator(".rc-name")).to_have_text(["alpha.pdf"])
    # refused: nothing goes
    page.once("dialog", lambda d: d.dismiss())
    page.get_by_role("button", name="Effacer la liste").click()
    page.wait_for_timeout(300)
    expect(page.locator(ROWS)).to_have_count(3)
    asked = []
    page.once("dialog", lambda d: (asked.append(d.message), d.accept()))
    page.get_by_role("button", name="Effacer la liste").click()
    expect(page.locator(ROWS + " .rc-name")).to_have_text(["alpha.pdf"])
    assert len(asked) == 1 and "épinglés restent" in asked[0]
    expect(page.locator("#rc-clear")).to_have_count(0)
    # the pinned row leaves by its own button only
    page.get_by_role("button", name="Retirer alpha.pdf de la liste").click()
    expect(page.locator(ROWS)).to_have_count(0)


# ---- point 3: pinned rows at the top, outside the bound of twenty ------------------------------

def test_point_3_pin_keeps_a_file_at_the_top_and_unpin_brings_it_back(page, ui, pdfs):
    for name in ("alpha.pdf", "beta.pdf", "gamma.pdf"):
        open_then_close(page, ui, pdfs[name])
    expect(page.locator(ROWS + " .rc-name")).to_have_text(["gamma.pdf", "beta.pdf", "alpha.pdf"])
    pin = page.get_by_role("button", name="Épingler alpha.pdf")
    expect(pin).to_have_attribute("aria-pressed", "false")
    pin.click()
    expect(page.locator("#rc-title-pinned")).to_have_text("Épinglés")
    expect(page.locator(ROWS + " .rc-name")).to_have_text(["alpha.pdf", "gamma.pdf", "beta.pdf"])
    pin = page.get_by_role("button", name="Épingler alpha.pdf")
    expect(pin).to_have_attribute("aria-pressed", "true")
    expect(pin).to_have_text("Épinglé")
    expect(pin).to_be_focused()  # the focus follows the button through the redraw
    open_then_close(page, ui, pdfs["beta.pdf"])  # another opening does not pass over it
    expect(page.locator(ROWS + " .rc-name")).to_have_text(["alpha.pdf", "beta.pdf", "gamma.pdf"])
    page.get_by_role("button", name="Épingler alpha.pdf").click()
    expect(page.locator("#rc-title-pinned")).to_have_count(0)
    expect(page.get_by_role("list", name="Récents").locator(".rc-name")).to_have_text(
        ["beta.pdf", "gamma.pdf", "alpha.pdf"])


def test_point_3_pinned_files_are_outside_the_twenty(page, server, many):
    for path in many[:21]:
        call(server, "/open", {"path": str(path)})
    call(server, "/pin", {"path": str(many[5]), "pinned": True})
    call(server, "/open", {"path": str(many[21])})
    call(server, "/open", {"path": str(many[22])})
    page.evaluate("Editor.recents.refresh()")
    expect(page.get_by_role("list", name="Épinglés").locator(".rc-name")).to_have_text([many[5].name])
    expect(page.get_by_role("list", name="Récents").locator(".rc-row")).to_have_count(20)
    expect(page.locator(ROWS)).to_have_count(21)


# ---- point 4: a file gone, a share that does not answer ----------------------------------------

def test_point_4_a_missing_file_says_so_and_its_click_tells_why(page, ui, pdfs):
    open_then_close(page, ui, pdfs["alpha.pdf"])
    open_then_close(page, ui, pdfs["beta.pdf"])
    pdfs["beta.pdf"].unlink()
    page.evaluate("Editor.recents.refresh()")
    row = page.locator(ROWS).filter(has_text="beta.pdf")
    expect(row.locator(".rc-date")).to_have_text("introuvable")
    button = row.locator(".rc-open")
    expect(button).to_have_attribute("aria-label", "beta.pdf, introuvable, dossier " + str(pdfs["beta.pdf"].parent))
    before = len([u for u in page.requests if "/api/document/open-path" in u])
    button.click()
    expect(page.locator(".message.warning").first).to_contain_text("« beta.pdf » est introuvable")
    expect(page.locator("#empty-state")).to_be_visible()
    assert len([u for u in page.requests if "/api/document/open-path" in u]) == before
    # back on the disk: the same row opens it
    pdfs["beta.pdf"].write_bytes(e01_pdfs.simple_pdf())
    button.click()
    ui.wait_open(page, "beta.pdf", 1)


def test_point_4_a_share_that_does_not_answer_never_holds_the_home(page, ui, pdfs, monkeypatch):
    from app.routes import recents

    open_then_close(page, ui, pdfs["alpha.pdf"])
    open_then_close(page, ui, pdfs["beta.pdf"])
    slow = str(pdfs["beta.pdf"])
    release = threading.Event()
    real = recents.probe

    def probe(path):
        if path == slow:
            release.wait(30)  # what os.path.isfile does on a share that does not answer
        return real(path)

    monkeypatch.setattr(recents, "probe", probe)
    try:
        start = time.monotonic()
        page.evaluate("Editor.recents.refresh()")
        spent = time.monotonic() - start
        # PROBE_WAIT (0.8 s) on the files, the rest is the page and the server: room for a loaded PC
        assert spent < 2, f"the list waited {spent:.2f} s"
        row = page.locator(ROWS).filter(has_text="beta.pdf")
        expect(row.locator(".rc-date")).to_have_text("injoignable")
        expect(page.locator(ROWS).filter(has_text="alpha.pdf").locator(".rc-date")).to_have_text("aujourd'hui")
        start = time.monotonic()
        row.locator(".rc-open").click()
        expect(page.locator(".message.warning").first).to_contain_text("« beta.pdf » est injoignable",
                                                                       timeout=3000)
        assert time.monotonic() - start < 3
        # the page goes on: another row opens at once
        page.get_by_role("button", name="Ouvrir alpha.pdf, dossier " + str(pdfs["alpha.pdf"].parent)
                         + ", ouvert aujourd'hui").click()
        ui.wait_open(page, "alpha.pdf", 1)
    finally:
        release.set()


# ---- point 5: a protected PDF asks its password again --------------------------------------------

def test_point_5_a_protected_pdf_asks_its_password_and_none_is_kept(page, ui, tmp_path, _preferences_file):
    secret = tmp_path / "chiffre.pdf"
    secret.write_bytes(e01_pdfs.encrypted_pdf())
    page.evaluate("p => { Editor._openPath(p); }", str(secret))
    dialog = page.get_by_role("dialog", name="Document protégé")
    expect(dialog).to_be_visible()
    page.get_by_label("Mot de passe", exact=True).fill(e01_pdfs.PASSWORD)
    page.get_by_role("button", name="Ouvrir le document").click()
    ui.wait_open(page, "chiffre.pdf", 1)
    page.evaluate("Editor.closeDocument()")
    page.locator(ROWS).filter(has_text="chiffre.pdf").locator(".rc-open").click()
    expect(dialog).to_be_visible()
    expect(page.get_by_label("Mot de passe", exact=True)).to_have_value("")
    page.get_by_label("Mot de passe", exact=True).fill(e01_pdfs.PASSWORD)
    page.get_by_role("button", name="Ouvrir le document").click()
    ui.wait_open(page, "chiffre.pdf", 1)
    page.wait_for_load_state("networkidle")
    read = 0
    for stored in _preferences_file.parent.iterdir():
        if stored.name == "recents.lock":  # empty, and held while a call runs
            continue
        try:
            content = stored.read_bytes()
        except FileNotFoundError:  # a temporary file that took its final name between the list and here
            assert stored.suffix == ".tmp", stored.name
            content = _preferences_file.parent.joinpath("recents.json").read_bytes()
        assert e01_pdfs.PASSWORD.encode() not in content, stored.name
        read += 1
    assert read


# ---- point 6: two writers at once --------------------------------------------------------------

def test_point_6_two_servers_writing_at_once_lose_nothing(page, server, make_server, many, _preferences_file):
    other = make_server()  # the child of a second tab: the same store

    def tell(i):
        call(server if i % 2 else other, "/open", {"path": str(many[i])})

    with ThreadPoolExecutor(max_workers=12) as pool:
        list(pool.map(tell, range(20)))
    assert sorted(e["path"] for e in store_of(_preferences_file)["recents"]) == sorted(str(p) for p in many[:20])
    page.evaluate("Editor.recents.refresh()")
    expect(page.locator(ROWS)).to_have_count(20)


# ---- point 7: the tabs of the last session -------------------------------------------------------

def test_point_7_the_session_is_offered_at_the_next_launch_never_opened_by_itself(make_page, server, ui, pdfs):
    first = make_page(server)
    expect(first.locator("#rc-session")).to_have_count(0)
    first.evaluate("p => Editor._openPath(p)", str(pdfs["gamma.pdf"]))
    ui.wait_open(first, "gamma.pdf", 1)
    # the session is told as soon as a document is open, not at the closing of the window
    from app.routes import recents

    deadline = time.monotonic() + 5
    while recents.read()["session"] != [str(pdfs["gamma.pdf"])]:
        assert time.monotonic() < deadline, recents.read()
        time.sleep(0.05)
    first.context.close()  # the window closed with gamma.pdf open, no question asked

    again = make_page(server)  # the next launch
    again.evaluate("Editor.closeDocument()")
    expect(again.locator("#empty-state")).to_be_visible()
    button = again.get_by_role("button", name="Rouvrir les onglets de la dernière session")
    expect(button).to_be_visible()
    again.wait_for_timeout(500)
    assert again.evaluate("Editor.state.doc") is None  # never by itself
    button.click()
    ui.wait_open(again, "gamma.pdf", 1)
    again.evaluate("Editor.closeDocument()")
    expect(again.locator("#empty-state")).to_be_visible()
    expect(again.locator("#rc-session")).to_have_count(0)  # offered once per launch


def test_point_7_the_files_that_are_missing_are_named(make_page, server, ui, pdfs):
    call(server, "/session", {"paths": [str(pdfs["alpha.pdf"]), str(pdfs["beta.pdf"])]})
    pdfs["beta.pdf"].unlink()
    page = make_page(server)  # the next launch
    page.get_by_role("button", name="Rouvrir les onglets de la dernière session").click()
    ui.wait_open(page, "alpha.pdf", 1)
    expect(page.locator(".message.warning").first).to_contain_text("beta.pdf")
    expect(page.locator(".message.warning").first).to_contain_text("introuvable")


def test_point_7_a_window_closed_with_no_tab_offers_nothing(make_page, server, ui, pdfs):
    first = make_page(server)
    first.evaluate("p => Editor._openPath(p)", str(pdfs["alpha.pdf"]))
    ui.wait_open(first, "alpha.pdf", 1)
    first.evaluate("Editor.closeDocument()")
    expect(first.locator(ROWS)).to_have_count(1)
    first.wait_for_timeout(300)
    first.context.close()
    again = make_page(server)
    expect(again.locator(ROWS)).to_have_count(1)
    expect(again.locator("#rc-session")).to_have_count(0)


# ---- point 8: the title, as the window composes it -------------------------------------------------

def test_point_8_the_title_follows_the_document_shown(page, ui, pdfs):
    from app import window

    def title():
        return window.title_of(page.evaluate(window.TITLE_SCRIPT))

    assert title() == window.TITLE
    page.evaluate("p => Editor._openPath(p)", str(pdfs["alpha.pdf"]))
    ui.wait_open(page, "alpha.pdf", 1)
    assert title() == "alpha.pdf : " + window.TITLE
    page.evaluate("Editor.api('/api/pages/rotate', {json: {pages: [0], delta: 90}}).then(() => Editor.refresh())")
    expect(page.locator("#doc-name")).to_have_text("alpha.pdf")
    page.wait_for_function("Editor.state.doc.modified")
    assert title() == "alpha.pdf (modifié) : " + window.TITLE
    page.evaluate("Editor.api('/api/document/save', {json: {}}).then(() => Editor.refresh())")
    page.wait_for_function("!Editor.state.doc.modified")
    assert title() == "alpha.pdf : " + window.TITLE
    page.evaluate("Editor.closeDocument()")
    assert title() == window.TITLE


# ---- point 9: no longer keep the list ------------------------------------------------------------

def test_point_9_no_longer_keeping_stops_and_deletes_until_asked(make_page, server, ui, pdfs, _preferences_file):
    page = make_page(server)
    open_then_close(page, ui, pdfs["alpha.pdf"])
    store = _preferences_file.parent / "recents.json"
    assert store.exists()
    asked = []
    page.once("dialog", lambda d: (asked.append(d.message), d.accept()))
    page.get_by_role("button", name="Ne plus garder les fichiers récents").click()
    expect(page.get_by_text("Les fichiers récents ne sont pas gardés.")).to_be_visible()
    expect(page.locator(ROWS)).to_have_count(0)
    expect(page.get_by_role("button", name="Garder les fichiers récents")).to_be_focused()
    assert len(asked) == 1 and "effacés" in asked[0]
    assert not store.exists()
    open_then_close(page, ui, pdfs["beta.pdf"], listed=False)
    assert not store.exists()
    page.context.close()
    # a relaunch keeps the choice, and the file stays deleted
    again = make_page(server)
    expect(again.get_by_text("Les fichiers récents ne sont pas gardés.")).to_be_visible()
    open_then_close(again, ui, pdfs["gamma.pdf"], listed=False)
    assert not store.exists()
    for left in _preferences_file.parent.iterdir():
        if left.name != "recents.lock":  # empty, and held while a call runs
            assert b"pdf" not in left.read_bytes().lower(), left.name
    again.get_by_role("button", name="Garder les fichiers récents").click()
    expect(again.get_by_text("Les fichiers récents ne sont pas gardés.")).to_have_count(0)
    open_then_close(again, ui, pdfs["gamma.pdf"])
    expect(again.locator(ROWS + " .rc-name")).to_have_text(["gamma.pdf"])

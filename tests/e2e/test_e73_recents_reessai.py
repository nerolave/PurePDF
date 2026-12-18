"""Step 73, the frozen negative control: the recent files of a share that answers late, and « Actualiser ».

Recipe: .claude/conv/editeur-pdf/recettes/73.md; each test names the point it holds. Chromium on the
real server; the share is simulated by replacing the probe of app/routes/recents.py (the server runs
in the process of the test), as tests/e2e/test_e47_accueil.py does: the folder « answers » when the
test says so, no address of the network is ever asked. The bound of 30 s is run on the clock of
Playwright (the requests stay real); the first test lets the real time go.
"""

from __future__ import annotations

import re
import time
from pathlib import Path

import httpx
import pytest
from playwright.sync_api import expect

from app.engine.document import DocumentError
from app.routes import recents
from fixtures import e01_pdfs
from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401 - autouse: never the real folder of the preferences

ROWS = "#rc-home .rc-row"
WAITING = "connexion au réseau…"
GUIDE = Path(__file__).resolve().parents[2] / "docs" / "guide.md"


class Share:
    """The folder « partage »: its files are unreachable until ``up`` (all) or ``back`` (by name)."""

    def __init__(self, folder: Path, real) -> None:
        self.folder, self.real = folder, real
        self.up = False
        self.back: set[str] = set()
        self.delay = 0.0    # what the first access to a share asleep takes

    def probe(self, path: str) -> str:
        if Path(path).parent != self.folder:
            return self.real(path)
        if self.up and self.delay:
            time.sleep(self.delay)
            self.delay = 0.0
        return self.real(path) if self.up or Path(path).name in self.back else "unreachable"


@pytest.fixture
def share(tmp_path, monkeypatch):
    folder = tmp_path / "partage"
    folder.mkdir()
    made = Share(folder, recents.probe)
    monkeypatch.setattr(recents, "probe", made.probe)
    return made


def call(server, route, body):
    reply = httpx.post(server.url + "/api/recents" + route, json=body, headers=server.headers(), timeout=20)
    assert reply.status_code == 200, reply.text


def fill(server, folder, *names):
    """Files of ``folder`` opened one after the other: the last one is the first row."""
    for name in names:
        (folder / name).write_bytes(e01_pdfs.simple_pdf())
        call(server, "/open", {"path": str(folder / name)})


@pytest.fixture
def clocked(browser):
    """The page of a launch whose timers follow the clock of Playwright."""
    contexts = []

    def factory(server):
        context = browser.new_context(viewport={"width": 1280, "height": 900}, reduced_motion="reduce")
        contexts.append(context)
        page = context.new_page()
        page.requests, page.pending = [], []

        def sent(request):
            page.requests.append((request.method, request.url))
            if "/api/recents" in request.url:
                page.pending.append(request)

        def over(request):
            if request in page.pending:
                page.pending.remove(request)

        page.on("request", sent)
        page.on("requestfinished", over)
        page.on("requestfailed", over)
        page.set_default_timeout(10000)
        page.clock.install()
        page.goto(server.page_url)
        page.wait_for_function("window.Editor && Editor.ready")
        page.evaluate("Editor.ready")
        return page

    yield factory
    for context in contexts:
        context.close()


def reads(page):
    """The readings of the list the page has asked so far."""
    return len([1 for method, url in page.requests if method == "GET" and url.endswith("/api/recents")])


def settle(page):
    """Wait until every call of the list sent so far is answered."""
    page.wait_for_timeout(30)
    deadline = time.monotonic() + 10
    while page.pending:
        assert time.monotonic() < deadline, page.pending
        page.wait_for_timeout(20)


def forward(page, seconds):
    """Let the timers of the page run ``seconds``, one second at a time, each reading answered."""
    for _ in range(seconds):
        page.clock.run_for(1000)
        settle(page)


def row(page, name):
    return page.locator(ROWS).filter(has=page.locator(".rc-name", has_text=name))


def date(page, name):
    return row(page, name).locator(".rc-date")


def color(locator):
    return locator.evaluate("e => getComputedStyle(e).color")


# ---- points 1 and 2: the retry, in real time ------------------------------------------------------

def test_point_1_and_2_a_share_that_answers_late_gives_the_row_back_without_a_gesture(
        make_page, server, share, tmp_path, ui):
    local = tmp_path / "local"
    local.mkdir()
    fill(server, local, "ici.pdf", "parti.pdf")
    fill(server, share.folder, "rapport.pdf")
    (local / "parti.pdf").unlink()
    page = make_page(server)
    late = date(page, "rapport.pdf")
    expect(late).to_have_text(WAITING)
    started = time.monotonic()
    assert color(late) == color(date(page, "ici.pdf"))          # the quiet color of a date
    assert color(late) != color(date(page, "parti.pdf"))        # never the red of a file that is gone
    expect(date(page, "parti.pdf")).to_have_text("introuvable")   # point 5: said at once
    expect(row(page, "rapport.pdf")).to_have_attribute("data-state", "unreachable")
    opener = row(page, "rapport.pdf").locator(".rc-open")
    expect(opener).to_have_attribute("aria-label", f"rapport.pdf, {WAITING}, dossier {share.folder}")
    expect(opener).to_have_attribute("title", f"{share.folder / 'rapport.pdf'} ({WAITING})")
    share.up = True
    expect(late).to_have_text("aujourd'hui", timeout=8000)
    assert time.monotonic() - started > 2, "the row came back before the reading of the retry"
    opener.click()
    ui.wait_open(page, "rapport.pdf", 1)


# ---- point 3: the end of the retry ----------------------------------------------------------------

def test_point_3_after_thirty_seconds_the_row_is_unreachable_and_nothing_is_read_any_more(
        clocked, server, share):
    fill(server, share.folder, "rapport.pdf")
    page = clocked(server)
    expect(date(page, "rapport.pdf")).to_have_text(WAITING)
    before = reads(page)
    forward(page, 20)
    expect(date(page, "rapport.pdf")).to_have_text(WAITING)
    assert 3 <= reads(page) - before <= 5
    forward(page, 12)
    expect(date(page, "rapport.pdf")).to_have_text("injoignable")
    expect(row(page, "rapport.pdf")).not_to_have_class(re.compile("rc-wait"))
    asked = reads(page)
    assert asked - before <= 6
    forward(page, 60)
    assert reads(page) == asked, "the list is still read after the end of the retry"
    expect(date(page, "rapport.pdf")).to_have_text("injoignable")


def test_point_3_the_retry_ends_once_no_row_is_unreachable(clocked, server, share):
    fill(server, share.folder, "a.pdf", "b.pdf")
    page = clocked(server)
    expect(page.locator("#rc-home .rc-wait")).to_have_count(2)
    share.back.add("a.pdf")
    forward(page, 6)
    expect(date(page, "a.pdf")).to_have_text("aujourd'hui")
    expect(date(page, "b.pdf")).to_have_text(WAITING)
    share.up = True
    forward(page, 5)
    expect(date(page, "b.pdf")).to_have_text("aujourd'hui")
    asked = reads(page)
    share.up = False   # lost again: no second retry in this launch
    forward(page, 40)
    assert reads(page) == asked
    page.evaluate("Editor.recents.refresh()")
    expect(date(page, "b.pdf")).to_have_text("injoignable")


def test_point_3_a_document_opened_ends_the_retry_and_the_way_back_starts_none(
        clocked, server, share, tmp_path, ui):
    local = tmp_path / "local"
    local.mkdir()
    fill(server, share.folder, "rapport.pdf")
    fill(server, local, "ici.pdf")
    page = clocked(server)
    expect(date(page, "rapport.pdf")).to_have_text(WAITING)
    row(page, "ici.pdf").locator(".rc-open").click()
    ui.wait_open(page, "ici.pdf", 1)
    asked = reads(page)
    forward(page, 12)
    assert reads(page) == asked, "the list is read under an open document"
    # drawn already as the way back shows it, before any new reading
    assert date(page, "rapport.pdf").text_content() == "injoignable"
    page.evaluate("Editor.closeDocument()")
    expect(page.locator("#empty-state")).to_be_visible()
    expect(date(page, "rapport.pdf")).to_have_text("injoignable")
    page.wait_for_load_state("networkidle")
    asked = reads(page)
    forward(page, 12)
    assert reads(page) == asked, "the way back to the home screen started a retry"


def test_point_1_a_first_list_refused_for_a_passing_cause_does_not_use_the_retry_up(
        clocked, server, share, monkeypatch):
    fill(server, share.folder, "rapport.pdf")
    real, refused = recents.start_session, []

    def start(wait=None):
        if not refused:
            refused.append(1)
            raise DocumentError("recents_busy", "held by another window", status=503)
        return real(wait)

    monkeypatch.setattr(recents, "start_session", start)
    page = clocked(server)
    expect(page.locator(".rc-busy")).to_be_visible()   # precondition: the start was refused
    forward(page, 3)
    expect(date(page, "rapport.pdf")).to_have_text(WAITING)
    share.up = True
    forward(page, 6)
    expect(date(page, "rapport.pdf")).to_have_text("aujourd'hui")


def test_point_1_a_click_on_a_waiting_row_says_why_and_the_retry_goes_on(clocked, server, share):
    fill(server, share.folder, "rapport.pdf")
    page = clocked(server)
    expect(date(page, "rapport.pdf")).to_have_text(WAITING)
    row(page, "rapport.pdf").locator(".rc-open").click()
    expect(page.locator(".message.warning").first).to_contain_text("« rapport.pdf » est injoignable")
    expect(date(page, "rapport.pdf")).to_have_text(WAITING)
    share.up = True
    forward(page, 6)
    expect(date(page, "rapport.pdf")).to_have_text("aujourd'hui")


# ---- point 4: « Actualiser » ----------------------------------------------------------------------

def ended(page):
    """The retry of the launch is over, the share still down."""
    forward(page, 32)
    expect(page.locator("#rc-home .rc-wait")).to_have_count(0)


def test_point_4_one_click_is_enough_for_a_share_asleep(make_page, server, share, tmp_path):
    local = tmp_path / "local"
    local.mkdir()
    fill(server, local, "ici.pdf")
    page = make_page(server)
    fill(server, share.folder, "rapport.pdf")   # after the first list: no retry in this launch
    page.evaluate("Editor.recents.refresh()")
    expect(date(page, "rapport.pdf")).to_have_text("injoignable")
    share.up, share.delay = True, 2.4
    page.get_by_role("button", name="Actualiser", exact=True).click()
    expect(date(page, "rapport.pdf")).to_have_text(WAITING)   # the check is said on the screen
    expect(date(page, "rapport.pdf")).to_have_text("aujourd'hui", timeout=8000)


@pytest.mark.parametrize("key", ["Enter", "Space"])
def test_point_4_the_keyboard_checks_every_row_and_keeps_the_focus(clocked, server, share, tmp_path, key):
    local = tmp_path / "local"
    local.mkdir()
    fill(server, local, "ici.pdf")
    fill(server, share.folder, "rapport.pdf")
    page = clocked(server)
    ended(page)
    (local / "ici.pdf").unlink()
    share.up = True
    page.locator("#rc-forget").focus()
    page.keyboard.press("Shift+Tab")   # reached by the keyboard
    expect(page.locator("#rc-refresh")).to_be_focused()
    page.keyboard.press(key)
    expect(date(page, "rapport.pdf")).to_have_text("aujourd'hui")
    expect(date(page, "ici.pdf")).to_have_text("introuvable")
    expect(page.locator("#rc-refresh")).to_be_focused()


def test_point_4_a_share_still_down_is_read_twice_at_most_whatever_the_clicks(clocked, server, share):
    fill(server, share.folder, "rapport.pdf")
    page = clocked(server)
    ended(page)
    asked = reads(page)
    for _ in range(4):
        page.locator("#rc-refresh").click()
    expect(date(page, "rapport.pdf")).to_have_text(WAITING)
    forward(page, 5)
    expect(date(page, "rapport.pdf")).to_have_text("injoignable")
    assert reads(page) - asked == 2
    forward(page, 30)
    assert reads(page) - asked == 2, "« Actualiser » started a loop"


def test_point_4_during_the_retry_it_neither_lengthens_nor_starts_it_again(clocked, server, share):
    fill(server, share.folder, "rapport.pdf")
    page = clocked(server)
    expect(date(page, "rapport.pdf")).to_have_text(WAITING)
    forward(page, 11)
    asked = reads(page)
    page.locator("#rc-refresh").click()
    settle(page)
    forward(page, 21)
    expect(date(page, "rapport.pdf")).to_have_text("injoignable")
    asked = reads(page)
    forward(page, 40)
    assert reads(page) == asked


def test_point_4_one_button_at_the_head_of_the_first_group_beside_clear(make_page, server, share, tmp_path):
    local = tmp_path / "local"
    local.mkdir()
    fill(server, local, "a.pdf", "b.pdf")
    page = make_page(server)
    refresh, clear = page.locator("#rc-refresh"), page.locator("#rc-clear")

    def same_head(button, title):
        b, t = button.bounding_box(), page.locator(title).bounding_box()
        return abs((b["y"] + b["height"] / 2) - (t["y"] + t["height"] / 2)) < 4 and b["x"] >= t["x"] + t["width"]

    # the recents alone: the title, « Actualiser », « Effacer la liste » on one line
    expect(refresh).to_have_text("Actualiser")
    assert same_head(refresh, "#rc-title-recents") and same_head(clear, "#rc-title-recents")
    r, c = refresh.bounding_box(), clear.bounding_box()
    assert r["x"] + r["width"] <= c["x"]
    left = page.locator(ROWS).first.bounding_box()["x"]
    assert abs(page.locator("#rc-title-recents").bounding_box()["x"] - left) < 4
    # both groups: at the head of the pinned ones, « Effacer la liste » stays with the recents
    page.get_by_role("button", name="Épingler a.pdf").click()
    expect(page.locator("#rc-title-pinned")).to_be_visible()
    expect(refresh).to_have_count(1)
    assert same_head(refresh, "#rc-title-pinned") and same_head(clear, "#rc-title-recents")
    # the pinned alone: still there, at the right edge of the list
    page.get_by_role("button", name="Épingler b.pdf").click()
    expect(clear).to_have_count(0)
    expect(refresh).to_have_count(1)
    assert same_head(refresh, "#rc-title-pinned")
    r, side = refresh.bounding_box(), page.locator(ROWS).first.bounding_box()
    assert abs(r["x"] + r["width"] - side["x"] - side["width"]) < 4
    (local / "a.pdf").unlink()
    refresh.click()
    expect(date(page, "a.pdf")).to_have_text("introuvable")


# ---- the focus and the scroll through the readings of the retry -----------------------------------

@pytest.mark.parametrize("selector", ['.rc-row:nth-child(12) [data-part="open"]',
                                      '.rc-row:nth-child(12) [data-part="pin"]',
                                      '.rc-row:nth-child(12) [data-part="remove"]', "#rc-refresh", "#rc-clear"])
def test_the_focus_and_the_scroll_stay_through_a_reading(clocked, server, share, selector):
    names = [f"doc {i:02d}.pdf" for i in range(20)]
    fill(server, share.folder, *names)
    page = clocked(server)
    expect(page.locator("#rc-home .rc-wait")).to_have_count(20)
    page.locator("#rc-home " + selector).focus()
    # the user scrolled on with the wheel: the focus may be out of sight, the list must not move
    top = page.evaluate("""() => { const b = document.getElementById('rc-scroll'); b.scrollTop = 160;
                                   window.__e73_box = b; return b.scrollTop; }""")
    assert top == 160
    where = "() => { const a = document.activeElement, r = a.closest('.rc-row'); " \
            "return [a.id, a.dataset.part || '', r ? r.dataset.path : '']; }"
    was = page.evaluate(where)
    share.back.add(names[0])
    forward(page, 6)
    expect(date(page, names[0])).to_have_text("aujourd'hui")
    assert page.evaluate("!window.__e73_box.isConnected")   # precondition: the list was drawn again
    assert page.evaluate(where) == was
    assert page.evaluate("document.getElementById('rc-scroll').scrollTop") == 160


# ---- point 7: the guide ---------------------------------------------------------------------------

def test_point_7_the_guide_says_the_retry_and_the_button():
    text = GUIDE.read_text(encoding="utf-8")
    start = text.index("### Reprendre le travail")
    body = text[start:text.index("\n### ", start + 1)]
    said = [p for p in body.split("\n\n") if WAITING in p]
    assert len(said) == 1
    for words in ("toutes les 5 secondes", "30 secondes au plus", "« Actualiser »"):
        assert words in said[0], words
    assert not re.search(r" [–—-] |[–—]| [:;?!%]", said[0])

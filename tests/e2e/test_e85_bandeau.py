"""Step 85: every message shows in a banner floating at the top of the page area.

One test or more per point of the recipe: the look and the place (1), the lives and the fade (2),
the mouse and the focus that hold a banner (3), three at most and the errors kept (4), nothing
covered at the top of the page area, narrow, full screen and in both themes (5), the panel that
keeps everything and one single announcement (6).
"""

from __future__ import annotations

import pytest
from playwright.sync_api import expect

import test_e09_captures_aide as aide
from test_e71_glisser_au_doigt import finger_page  # noqa: F401
from volet_droit import toggle_panel

BANNERS = "#toast-slot .toast"
LEVELS = {"info": "accent", "success": "ok", "warning": "warn", "error": "danger"}
TOP_PIECES = ["#tool-pill", "#stuck-banner", "#e84-progress", "#e84-proposal", "#scanedit-analysis"]


def _open(page, ui):
    ui.open_bytes(page, "dossier.pdf", aide.atelier_pdf())
    ui.wait_open(page, "dossier.pdf", 6)
    _clear(page)


def _clear(page):
    page.evaluate("document.querySelectorAll('#toast-slot .toast').forEach((b) => b.remove())")


def _notify(page, level, text, **options):
    page.evaluate("([l, t, o]) => { Editor.notify(l, t, o); }", [level, text, options])


def _texts(page):
    return page.locator(BANNERS + ":not(.toast-leaving)").all_inner_texts()


def _life(page, text, limit):
    """Seconds until the banner of `text` starts to fade."""
    return page.evaluate("""([text, limit]) => new Promise((done) => {
      const from = performance.now();
      const look = () => {
        const b = [...document.querySelectorAll('#toast-slot .toast:not(.toast-leaving)')]
          .find((e) => e.textContent === text);
        const spent = (performance.now() - from) / 1000;
        if (!b || spent > limit) done(spent); else setTimeout(look, 20);
      };
      look();
    })""", [text, limit])


def _covered(page):
    """The pieces of the top of the page area a banner meets."""
    return page.evaluate("""([banners, pieces]) => {
      const met = [];
      for (const b of document.querySelectorAll(banners)) for (const s of pieces) {
        const p = document.querySelector(s);
        if (!p || !p.getClientRects().length) continue;
        const a = b.getBoundingClientRect(), c = p.getBoundingClientRect();
        if (a.left < c.right && c.left < a.right && a.top < c.bottom && c.top < a.bottom) met.push(s);
      }
      return met;
    }""", [BANNERS, TOP_PIECES])


# ---- point 1: the look and the place -------------------------------------------------------

@pytest.mark.parametrize("theme", ["clair", "sombre"])
def test_a_banner_centred_at_the_top_with_its_colour_icon_and_cross(page, ui, theme):
    _open(page, ui)
    if page.evaluate("document.documentElement.dataset.theme") != theme:
        page.locator("#btn-theme").click()
        page.wait_for_function("(t) => document.documentElement.dataset.theme === t", arg=theme)
    for level, variable in LEVELS.items():
        _clear(page)
        _notify(page, level, f"Niveau {level}")  # the panel is open: the banner shows all the same
        banner = page.locator(BANNERS)
        expect(banner).to_have_count(1)
        expect(banner).to_have_text(f"Niveau {level}")
        expect(banner.locator("svg.ic").first).to_be_visible()
        expect(banner.get_by_role("button", name="Fermer le message", exact=True)).to_be_visible()
        got = banner.evaluate("""(b, v) => {
          const probe = document.createElement('i'); probe.style.color = 'var(--' + v + ')';
          document.body.appendChild(probe); const want = getComputedStyle(probe).color; probe.remove();
          const r = b.getBoundingClientRect(), s = document.getElementById('stage').getBoundingClientRect();
          return {want, edge: getComputedStyle(b).borderLeftColor, icon: getComputedStyle(b.querySelector('.ic')).color,
                  off: (r.left + r.right) / 2 - (s.left + s.right) / 2, top: r.top - s.top};
        }""", variable)
        assert got["edge"] == got["icon"] == got["want"], (level, got)
        assert abs(got["off"]) <= 1 and 8 <= got["top"] <= 24, (level, got)


def test_a_text_of_a_file_is_shown_as_text(page):
    text = "Document ouvert\u00a0: <img src=x onerror=\"window.hit=1\"><b>a</b>.pdf"
    _notify(page, "error", text)
    expect(page.locator(BANNERS)).to_have_text(text)
    assert page.locator(f"{BANNERS} img, {BANNERS} b, #message-live img").count() == 0
    assert page.evaluate("window.hit") is None


# ---- point 2: the lives and the fade -------------------------------------------------------

@pytest.mark.parametrize("level, least, most", [("success", 4.5, 6), ("info", 4.5, 6), ("warning", 7.5, 9)])
def test_a_banner_leaves_after_its_life(page, ui, level, least, most):
    page.mouse.move(2, 400)
    _notify(page, level, "Un message")
    assert least <= _life(page, "Un message", 12) <= most
    expect(page.locator(BANNERS)).to_have_count(0, timeout=1000)


def test_an_error_stays_until_its_cross(page):
    _notify(page, "error", "Un échec")
    page.wait_for_timeout(9500)
    banner = page.locator(BANNERS)
    expect(banner).to_have_count(1)
    banner.get_by_role("button", name="Fermer le message").click()
    expect(banner).to_have_count(0)
    expect(page.locator("#messages .message.error")).to_have_text("Un échec")


def test_the_fade_is_cut_when_windows_reduces_the_animations(page):
    leave = """() => { document.querySelector('#toast-slot .toast-x').click();
      const b = document.querySelector('#toast-slot .toast');
      return b && [b.className, getComputedStyle(b).transitionDuration]; }"""
    page.emulate_media(reduced_motion="no-preference")
    _notify(page, "error", "Avec fondu")
    assert page.evaluate(leave) == ["toast error toast-leaving", "0.3s"]
    expect(page.locator(BANNERS)).to_have_count(0)
    page.emulate_media(reduced_motion="reduce")
    _notify(page, "error", "Sans fondu")
    assert page.locator(BANNERS).evaluate("b => getComputedStyle(b).animationName") == "none"
    assert page.evaluate(leave) is None


# ---- point 3: the mouse and the focus ------------------------------------------------------

def test_the_mouse_on_a_banner_holds_every_banner(page):
    _notify(page, "info", "Premier")
    _notify(page, "success", "Second")
    page.locator(BANNERS).last.hover()
    page.wait_for_timeout(7000)
    assert _texts(page) == ["Premier", "Second"]
    page.mouse.move(2, 400)
    assert 1 <= _life(page, "Second", 6) <= 3


def test_the_keyboard_holds_a_banner_and_closes_it(page, ui):
    _open(page, ui)
    page.locator("#btn-fit").focus()
    _notify(page, "info", "Au clavier")
    _notify(page, "error", "Une erreur")
    expect(page.locator("#btn-fit")).to_be_focused()  # a banner never takes the focus
    crosses = page.locator(BANNERS).get_by_role("button", name="Fermer le message")
    crosses.first.focus()
    page.wait_for_timeout(7000)
    assert _texts(page) == ["Au clavier", "Une erreur"]
    page.keyboard.press("Enter")
    expect(page.locator(BANNERS)).to_have_text(["Une erreur"])
    expect(crosses).to_be_focused()
    page.keyboard.press("Escape")
    expect(page.locator(BANNERS)).to_have_count(0)
    expect(page.locator("#btn-fit")).to_be_focused()


def test_the_cross_leaves_the_text_being_typed_alone(page, ui):
    _open(page, ui)
    page.keyboard.press("Control+f")
    page.locator("#find-input").fill("dossier")
    _notify(page, "error", "Une erreur")
    page.locator(BANNERS).get_by_role("button", name="Fermer le message").click()
    expect(page.locator(BANNERS)).to_have_count(0)
    expect(page.locator("#find-input")).to_be_focused()


def test_a_finger_closes_a_banner(finger_page):  # noqa: F811
    _notify(finger_page, "error", "Au doigt")
    cross = finger_page.locator(BANNERS).get_by_role("button", name="Fermer le message")
    box = cross.bounding_box()
    assert box["width"] >= 32 and box["height"] >= 32
    cross.tap()
    expect(finger_page.locator(BANNERS)).to_have_count(0)


def test_only_the_banner_takes_the_mouse(page, ui):
    _open(page, ui)
    _notify(page, "error", "Un")
    _notify(page, "error", "Deux")
    got = page.evaluate("""() => {
      const [a, b] = [...document.querySelectorAll('#toast-slot .toast')].map((e) => e.getBoundingClientRect());
      const at = (x, y) => !!document.elementFromPoint(x, y).closest('#toast-slot');
      const y = (a.top + a.bottom) / 2;
      return {on: at(a.left + 60, y), left: at(a.left - 4, y), right: at(a.right + 4, y),
              between: at(a.left + 60, (a.bottom + b.top) / 2), under: at(a.left + 60, b.bottom + 3)};
    }""")
    assert got == {"on": True, "left": False, "right": False, "between": False, "under": False}


# ---- point 4: three at most ----------------------------------------------------------------

def test_three_at_most_the_oldest_leaves_first_and_an_error_stays(page):
    _notify(page, "error", "Erreur")
    for i in range(1, 5):
        _notify(page, "info", f"Info {i}")
    assert _texts(page) == ["Erreur", "Info 3", "Info 4"]
    _notify(page, "error", "Erreur 2")
    _notify(page, "error", "Erreur 3")
    assert _texts(page) == ["Erreur", "Erreur 2", "Erreur 3"]
    # the panel shows no message any more (2026-12-23): one more banner, under the errors, for the last
    for i in (5, 6):
        _notify(page, "info", f"Info {i}")
        assert _texts(page) == ["Erreur", "Erreur 2", "Erreur 3", f"Info {i}"]
    expect(page.locator("#messages .message").last).to_have_text("Info 6")
    _notify(page, "error", "Erreur 4")
    assert _texts(page) == ["Erreur 2", "Erreur 3", "Erreur 4"]


def test_a_repeated_message_counts_in_its_banner(page):
    for _ in range(3):
        _notify(page, "warning", "Répété")
    banner = page.locator(BANNERS)
    expect(banner).to_have_count(1)
    expect(banner).to_have_attribute("data-count", "×3")


# ---- point 5: nothing covered --------------------------------------------------------------

@pytest.mark.parametrize("width", [640, 1024, 1440])
def test_the_tool_the_search_and_the_stuck_document_stay_uncovered(page, ui, width):
    page.set_viewport_size({"width": width, "height": 720})
    _open(page, ui)
    for i in range(3):
        _notify(page, "error", f"Une erreur assez longue pour tenir sur deux lignes dans la fenêtre étroite, {i}")
    alone = page.locator(BANNERS).first.bounding_box()["y"]
    ui.command(page, "Texte").click()
    expect(page.locator("#tool-pill")).to_be_visible()
    page.wait_for_timeout(100)
    assert _covered(page) == []
    assert page.locator(BANNERS).first.bounding_box()["y"] > alone
    page.keyboard.press("Control+f")
    expect(page.locator("#find-input")).to_be_focused()   # in the top bar since step 86
    page.wait_for_timeout(100)
    assert _covered(page) == []
    page.evaluate("document.getElementById('stuck-banner').hidden = false")
    page.wait_for_timeout(100)
    assert _covered(page) == []
    stage = page.locator("#stage").bounding_box()
    for banner in page.locator(BANNERS).all():
        box = banner.bounding_box()
        assert box["x"] >= stage["x"] and box["x"] + box["width"] <= stage["x"] + stage["width"]
    # all gone: the banners go back up
    page.evaluate("document.getElementById('stuck-banner').hidden = true")
    page.keyboard.press("Escape")
    page.locator("#tool-pill").get_by_role("button", name="Quitter").click()
    page.wait_for_timeout(100)
    assert abs(page.locator(BANNERS).first.bounding_box()["y"] - alone) <= 1


def test_the_share_of_a_reading_has_no_banner_and_chases_no_error(page, ui):
    _open(page, ui)
    _notify(page, "error", "Une erreur non lue")
    seen = page.evaluate("""async () => {
      const said = [], shown = new Set();
      new MutationObserver((rs) => rs.forEach((r) => r.addedNodes.forEach((n) => said.push(n.textContent))))
        .observe(document.getElementById('message-live'), {childList: true});
      let line = Editor.notify('info', 'Lecture en cours…', {banner: false});
      for (let i = 0; i < 6; i++) {
        EditorOcr.showProgress('Reconnaissance du texte', i, 6);
        line.remove();
        line = Editor.notify('info', 'Lecture en cours : ' + i, {banner: false, announce: false});
        await new Promise((r) => setTimeout(r, 60));
        document.querySelectorAll('#toast-slot .toast').forEach((b) => shown.add(b.textContent));
      }
      return {said, shown: [...shown]};
    }""")
    assert seen["shown"] == ["Une erreur non lue"]
    assert seen["said"] == ["Information\u00a0: Lecture en cours…"]
    assert _covered(page) == []  # the strip is on


def test_a_presentation_hides_the_banner_and_gives_it_back(page, ui):
    _open(page, ui)
    _notify(page, "warning", "Pendant la présentation")
    page.evaluate("document.documentElement.classList.add('e81-on')")
    expect(page.locator(BANNERS)).to_be_hidden()
    page.wait_for_timeout(9000)
    page.evaluate("document.documentElement.classList.remove('e81-on')")
    expect(page.locator(BANNERS)).to_be_visible()  # not read yet: two seconds are left at least
    expect(page.locator(BANNERS)).to_have_count(0, timeout=5000)


# ---- point 6: the panel, and one announcement ----------------------------------------------

def test_the_panel_keeps_everything_and_a_message_is_announced_once(page):
    live = page.evaluate("""() => [...document.querySelectorAll('[aria-live], [role=status], [role=alert], [role=log]')]
      .filter((e) => ['toast-slot', 'messages', 'message-live'].includes(e.id) || e.closest('#toast-slot, #msgbox'))
      .map((e) => [e.id, e.getAttribute('aria-live')])""")
    assert sorted(live) == [["message-live", "polite"], ["messages", "off"]]
    page.evaluate("""() => { window.said = [];
      new MutationObserver((rs) => rs.forEach((r) => r.addedNodes.forEach((n) => window.said.push(n.textContent))))
        .observe(document.getElementById('message-live'), {childList: true}); }""")
    for i in range(5):
        _notify(page, "error", f"Erreur {i}")
    toggle_panel(page)
    _notify(page, "success", "Panneau fermé")
    page.wait_for_timeout(100)
    assert page.evaluate("said") == [f"Erreur\u00a0: Erreur {i}" for i in range(5)] + ["Réussite\u00a0: Panneau fermé"]
    expect(page.locator("#messages .message")).to_have_count(6)
    expect(page.locator("#message-live > *")).to_have_count(0, timeout=4000)
    assert page.locator("#message-live").evaluate("e => e.closest('#stage') === null")

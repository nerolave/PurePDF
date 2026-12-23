"""Step 15, recipe points 4 to 9 in Chromium, and point 11 in the real window.

Recipe .claude/conv/editeur-pdf/recettes/15.md. The button « À Propos » (icon information) sits
at the bottom of the rail beside « Thème » and « Panneau »; a click opens the view of the panel
by Editor.showPanelView, five titled sections in order, the version read from the served page
equal to app.__version__, the creator word for word, Atelier tokens, contrast of 4.5:1 at least
in both themes, no overflow at 1024 px, also on the empty screen. Point 11 (captures of the real
pywebview window, clair and sombre) is skipped without EDITOR_TEST_REAL_WINDOW=1.
"""

from __future__ import annotations

import os
from pathlib import Path

import pymupdf
import pytest
from playwright.sync_api import expect

import app
from volet_droit import PanelToggle, toggle_panel
try:
    from app import versions
except ImportError:  # before step 15 (negative control): the tests fail on their assertions
    import types

    versions = types.SimpleNamespace(HISTORY=(), CREATOR=None)

TASKS = ["Pages", "Ajouter", "Annoter", "Corriger", "Formulaire", "Structure", "Protection", "Convertir"]
SECTIONS = ["Version", "Créateur", "Confidentialité", "Raccourcis clavier", "Mentions techniques et licences"]
CREATOR = "Valérian L'HEUDE"


def _pdf() -> bytes:
    doc = pymupdf.open()
    for n in range(2):
        doc.new_page(width=595, height=842).insert_text((60, 80), f"Page {n + 1}", fontsize=30)
    data = doc.tobytes()
    doc.close()
    return data


def _rail(page):
    return page.get_by_role("navigation", name="Tâches")


def _about(page):
    return _rail(page).get_by_role("button", name="À propos", exact=True)


def _view(page):
    return page.locator("#panel-slot")


def _open_view(page):
    _about(page).click()
    expect(_view(page)).to_be_visible()
    expect(_view(page).locator("#panel-slot-title")).to_have_text("À propos")
    expect(_view(page).locator("h3")).to_have_count(len(SECTIONS))


def _set_theme(page, theme):
    if page.evaluate("document.documentElement.dataset.theme") != theme:
        page.locator("#btn-theme").click()
        page.wait_for_function("(t) => document.documentElement.dataset.theme === t", arg=theme)


# ---- point 4 ----------------------------------------------------------------------------

def test_the_button_sits_at_the_bottom_of_the_rail_beside_theme_and_panel(page):
    button = _about(page)
    expect(button).to_be_visible()
    expect(button).to_have_attribute("title", "À propos")
    expect(button).to_have_class("util")
    assert button.locator("use").get_attribute("href") == "#i-info"
    rail = page.evaluate("""() => [...document.querySelectorAll('#rail > *')].map((e) =>
        e.dataset.task || e.id || e.className)""")
    assert rail == [t.lower() for t in ["pages", "ajouter", "annoter", "corriger", "formulaire", "structure",
                                        "protection", "convertir"]] + ["grow", "e80-rail", "btn-about", "btn-theme", "btn-options"], rail
    names = _rail(page).locator("button[data-task]").evaluate_all("(b) => b.map((x) => x.textContent.trim())")
    assert names == TASKS
    # at the bottom: under every task, just above the theme button
    last_task = _rail(page).get_by_role("button", name="Convertir", exact=True).bounding_box()
    about = button.bounding_box()
    theme = page.locator("#btn-theme").bounding_box()
    assert about["y"] > last_task["y"] + last_task["height"] + 20
    assert abs(about["x"] - theme["x"]) < 1 and about["y"] + about["height"] <= theme["y"] + 0.5
    assert theme["y"] - (about["y"] + about["height"]) < 8


# ---- points 5 and 9 ---------------------------------------------------------------------

def test_the_view_opens_on_the_empty_screen(page):
    expect(page.locator("#doc-name")).to_have_count(1)
    assert page.evaluate("Editor.state.doc") is None
    _open_view(page)
    expect(page.locator("#task-view")).to_be_hidden()
    assert page.evaluate("document.getElementById('app-frame').dataset.volet") == "ouvert"
    expect(_view(page)).to_contain_text(app.__version__)
    expect(_view(page)).to_contain_text(CREATOR)


def test_the_view_opens_the_hidden_panel_and_back_restores_it(page):
    toggle_panel(page)
    page.wait_for_function("document.getElementById('app-frame').dataset.volet === 'ferme'")
    _open_view(page)
    assert page.evaluate("document.getElementById('app-frame').dataset.volet") == "ouvert"
    expect(_about(page)).to_have_attribute("aria-expanded", "true")
    _view(page).locator("button.back").click()
    expect(_view(page)).to_be_hidden()
    page.wait_for_function("document.getElementById('app-frame').dataset.volet === 'ferme'")
    expect(_about(page)).to_have_attribute("aria-expanded", "false")


def test_back_gives_the_panel_its_task_and_a_second_click_closes(page, ui):
    ui.open_bytes(page, "deux.pdf", _pdf())
    ui.wait_open(page, "deux.pdf", 2)
    ui.open_task(page, "Structure")
    _open_view(page)
    # the view goes through Editor.showPanelView: the list of the task is hidden under it
    expect(page.locator("#task-view")).to_be_hidden()
    _view(page).locator("button.back").click()
    expect(_view(page)).to_be_hidden()
    expect(page.locator("#task-view")).to_be_visible()
    assert page.evaluate("Editor.currentTask()") == "structure"
    expect(_rail(page).get_by_role("button", name="Structure", exact=True)).to_have_attribute("aria-pressed", "true")
    # the button again: open, then closed by a second click, the task still the same
    _open_view(page)
    _about(page).click()
    expect(_view(page)).to_be_hidden()
    assert page.evaluate("Editor.currentTask()") == "structure"
    # a click on a task ends the view, and the button opens it again at once
    _open_view(page)
    ui.open_task(page, "Pages")
    expect(_view(page)).to_be_hidden()
    expect(_about(page)).to_have_attribute("aria-expanded", "false")
    _open_view(page)


def test_the_button_follows_the_view_as_it_is_seen(page):
    """B01, the whole category: the state of the button follows every way the view leaves the
    sight (panel hidden by the rail or any other way) or comes back (panel shown again)."""
    side = PanelToggle(page)
    _open_view(page)
    side.click()
    page.wait_for_function("document.getElementById('app-frame').dataset.volet === 'ferme'")
    expect(_about(page)).to_have_attribute("aria-expanded", "false")
    assert "is-on" not in (_about(page).get_attribute("class") or "").split()
    # the panel shown again by the rail: the view is still there, the button on again
    side.click()
    expect(_view(page).locator("#panel-slot-title")).to_have_text("À propos")
    expect(_about(page)).to_have_attribute("aria-expanded", "true")
    # hidden by any other way (the state of the frame): off, then one click shows the view
    page.evaluate("document.getElementById('app-frame').dataset.volet = 'ferme'")
    expect(_about(page)).to_have_attribute("aria-expanded", "false")
    _about(page).click()
    page.wait_for_function("document.getElementById('app-frame').dataset.volet === 'ouvert'")
    expect(_view(page).locator("#panel-slot-title")).to_have_text("À propos")
    expect(_about(page)).to_have_attribute("aria-expanded", "true")
    # a second click, the view seen, closes it
    _about(page).click()
    expect(_view(page)).to_be_hidden()
    expect(_about(page)).to_have_attribute("aria-expanded", "false")


# ---- points 6 and 7---------------------------------------------------------------------

def test_five_sections_in_order_with_their_contents(page):
    _open_view(page)
    view = _view(page)
    assert view.locator("h3").all_text_contents() == SECTIONS
    sections = view.locator("section.about-sec")
    expect(sections).to_have_count(5)
    texts = sections.all_inner_texts()
    privacy, keys, licenses = texts[2], texts[3], texts[4]
    for word in ("PC", "127.0.0.1", "Internet", "mise à jour"):
        assert word in privacy, word
    for word in ("Ctrl+S", "Enregistrer", "Ctrl+Z", "Annuler", "Ctrl+Y", "Rétablir", "Ctrl+clic", "Décocher",
                 "Molette", "Faire défiler les pages"):
        assert word in keys, word
    for word in ("PyMuPDF", "AGPL", "logiciel libre", "github.com/nerolave/PurePDF", "pywebview", "WebView2",
                 "Tesseract", "fra", "eng"):
        assert word in licenses, word
    assert "usage personnel" not in licenses
    # every section is named by its title
    for i, title in enumerate(SECTIONS):
        expect(sections.nth(i)).to_have_accessible_name(title)


def test_version_history_and_creator_read_in_the_served_page(page):
    _open_view(page)
    view = _view(page)
    shown = page.locator("#about-current-version").text_content()
    assert shown == app.__version__
    entry = view.locator(f'li.about-entry[data-version="{app.__version__}"]')
    expect(entry).to_have_count(1)
    first = versions.HISTORY[0]
    assert first["version"] == app.__version__
    expect(entry.locator("time")).to_have_text(first["date"])
    expect(entry.locator("time")).to_have_attribute("datetime", first["date"])
    assert entry.locator("li").all_text_contents() == list(first["changes"])
    entries = view.locator("li.about-entry").evaluate_all("(l) => l.map((x) => x.dataset.version)")
    assert entries == [e["version"] for e in versions.HISTORY]
    name = view.locator(".about-name").text_content()
    assert name == CREATOR == "Valérian L'HEUDE"
    assert "’" not in name


# ---- point 8 ----------------------------------------------------------------------------

_CONTRAST = """() => {
  const parse = (c) => {
    const m = c.match(/rgba?\\(([^)]+)\\)/);
    if (!m) return null;
    const p = m[1].split(/[ ,/]+/).filter(Boolean).map(Number);
    return [p[0], p[1], p[2], p.length > 3 ? p[3] : 1];
  };
  const over = (top, under) => {
    const a = top[3];
    return [0, 1, 2].map((i) => top[i] * a + under[i] * (1 - a)).concat([1]);
  };
  const background = (el) => {
    const layers = [];
    for (let e = el; e; e = e.parentElement) {
      const c = parse(getComputedStyle(e).backgroundColor);
      if (c && c[3] > 0) { layers.push(c); if (c[3] >= 1) break; }
    }
    let bg = [255, 255, 255, 1];
    for (const c of layers.reverse()) bg = over(c, bg);
    return bg;
  };
  const lum = (c) => {
    const f = (v) => { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); };
    return 0.2126 * f(c[0]) + 0.7152 * f(c[1]) + 0.0722 * f(c[2]);
  };
  const out = [];
  for (const el of document.querySelectorAll('#panel-slot *')) {
    const own = [...el.childNodes].some((n) => n.nodeType === 3 && n.textContent.trim());
    if (!own || !el.getClientRects().length) continue;
    const bg = background(el);
    const fg = over(parse(getComputedStyle(el).color), bg);
    const a = lum(fg), b = lum(bg);
    out.push({text: el.textContent.trim().slice(0, 40), tag: el.tagName,
              ratio: (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05),
              color: getComputedStyle(el).color, bg: 'rgb(' + bg.slice(0, 3).map(Math.round).join(', ') + ')'});
  }
  return out;
}"""

_TOKENS = ["--text", "--muted", "--accent-ink", "--chrome", "--chrome-2", "--chrome-3", "--line",
           "--line-strong", "--accent", "--accent-soft"]

_COLOURS = """(tokens) => {
  const probe = document.createElement('span');
  document.querySelector('#panel-slot').appendChild(probe);
  const resolved = {};
  for (const t of tokens) { probe.style.color = 'var(' + t + ')'; resolved[t] = getComputedStyle(probe).color; }
  probe.remove();
  const used = [];
  for (const el of document.querySelectorAll('#panel-slot .pb *, #panel-slot .pb')) {
    const s = getComputedStyle(el);
    used.push(['color', s.color, el.tagName + '.' + el.className]);
    if (s.backgroundColor !== 'rgba(0, 0, 0, 0)') used.push(['background', s.backgroundColor, el.tagName + '.' + el.className]);
  }
  return {resolved, used};
}"""


@pytest.mark.parametrize("theme", ["clair", "sombre"])
def test_tokens_and_contrast_in_both_themes(page, theme):
    _set_theme(page, theme)
    _open_view(page)
    measures = page.evaluate(_CONTRAST)
    assert len(measures) > 30, measures
    low = [m for m in measures if m["ratio"] < 4.5]
    assert not low, (theme, low)
    colours = page.evaluate(_COLOURS, _TOKENS)
    allowed = set(colours["resolved"].values())
    foreign = [u for u in colours["used"] if u[1] not in allowed]
    assert not foreign, (theme, colours["resolved"], foreign)


def test_the_view_scrolls_in_the_panel_without_overflow_at_1024(page):
    page.set_viewport_size({"width": 1024, "height": 768})
    _open_view(page)
    box = page.evaluate("""() => {
      const pb = document.querySelector('#panel-slot .pb');
      const r = pb.getBoundingClientRect();
      const out = [];
      for (const el of pb.querySelectorAll('*')) {
        const e = el.getBoundingClientRect();
        if (e.width && (e.left < r.left - 0.5 || e.right > r.right + 0.5)) out.push(el.tagName + ' ' + el.textContent.slice(0, 30));
      }
      return {scrollW: pb.scrollWidth, clientW: pb.clientWidth, scrollH: pb.scrollHeight, clientH: pb.clientHeight,
              overflowY: getComputedStyle(pb).overflowY, out, pageW: document.documentElement.scrollWidth};
    }""")
    assert box["scrollW"] <= box["clientW"], box
    assert box["out"] == [], box
    assert box["pageW"] <= 1024, box
    assert box["overflowY"] == "auto" and box["scrollH"] > box["clientH"], box
    # the wheel over the view brings the last section into view, inside the panel
    pb = _view(page).locator(".pb")
    b = pb.bounding_box()
    page.mouse.move(b["x"] + b["width"] / 2, b["y"] + b["height"] / 2)
    # as many turns of the wheel as the history is long (it grows with every version)
    for _ in range(box["scrollH"] // 400 + 5):
        page.mouse.wheel(0, 400)
    page.wait_for_function("(() => { const p = document.querySelector('#panel-slot .pb');"
                           "return p.scrollTop + p.clientHeight >= p.scrollHeight - 1; })()")
    last = _view(page).locator("section.about-sec").last.bounding_box()
    assert last["y"] + last["height"] <= b["y"] + b["height"] + 1, (last, b)
    side = page.locator("#side").bounding_box()
    assert side["x"] + side["width"] <= page.locator("#rail").bounding_box()["x"] + 0.5


# ---- point 11 ---------------------------------------------------------------------------

@pytest.mark.skipif(os.environ.get("EDITOR_TEST_REAL_WINDOW") != "1",
                    reason="set EDITOR_TEST_REAL_WINDOW=1 to drive the real window")
def test_captures_of_the_view_in_the_real_window(browser, tmp_path):
    from fixtures.e08_fenetre import real_window
    from test_e09_fenetre_reelle import _set_size

    captures = Path(os.environ.get("EDITEUR_PDF_CAPTURES") or tmp_path / "captures")
    captures.mkdir(parents=True, exist_ok=True)
    pdf = tmp_path / "deux.pdf"
    pdf.write_bytes(_pdf())
    written = []
    with real_window(pdf, tmp_path, browser.browser_type, ready_pages=2) as page:
        _set_size(page, page.context.browser, (1440, 900), captures)
        page.locator("#btn-about").click()
        expect(page.locator("#panel-slot-title")).to_have_text("À propos")
        assert page.locator("#about-current-version").text_content() == app.__version__
        assert page.locator("#panel-slot .about-name").text_content() == CREATOR
        for theme in ("clair", "sombre"):
            _set_theme(page, theme)
            page.mouse.move(2, 400)
            page.wait_for_timeout(300)
            low = [m for m in page.evaluate(_CONTRAST) if m["ratio"] < 4.5]
            assert not low, (theme, low)
            page.evaluate("document.querySelector('#panel-slot .pb').scrollTop = 0")
            page.wait_for_timeout(100)
            target = captures / f"apropos-{theme}.png"
            page.screenshot(path=str(target))
            written.append(target)
            # the other sections, the body of the view scrolled to its end
            page.evaluate("(() => { const p = document.querySelector('#panel-slot .pb'); p.scrollTop = p.scrollHeight; })()")
            page.wait_for_timeout(200)
            target = captures / f"apropos-{theme}-fin.png"
            page.screenshot(path=str(target))
            written.append(target)
        _set_theme(page, "clair")
        page.locator("#panel-slot button.back").click()
        expect(page.locator("#panel-slot")).to_be_hidden()
    assert all(p.stat().st_size > 10000 for p in written), written

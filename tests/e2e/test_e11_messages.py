"""Step 11, recipe points 1 to 7: the messages written in the box « Messages » of the panel.

Point 1: Editor.notify(level, text) writes a line in #messages (role status, name « Messages »),
at the bottom of the panel under the content of every task and of a view, over nothing.
Point 2: a fixed height (three to four short lines seen, a scroll beyond), the same with 0, 1
and 30 messages; « Aucun message. » when empty. Point 3: a line .message.<level>, the icon of
its level in its colour, the text, the time HH:MM; the most recent at the top and last in the
document; the textContent of a line is its text alone. Point 4: a repetition replaces its line
by a new one at the top with its count (« ×5 »), accessible name included. Point 5: no line
leaves by itself; the box keeps 50 lines. Point 6: panel closed or box out of view, one single
bubble (.toast, never .message) at the bottom right of the page, replaced by the next and gone
after four to eight seconds; panel open and box seen, no bubble. Point 7: colours by the
variables of app.css in the two themes, a contrast of 4.5:1 at least, the theme followed
without reload; captures of the real WebView2 window (skipped without EDITOR_TEST_REAL_WINDOW=1).
"""

from __future__ import annotations

import os
import re
import time
from pathlib import Path

import pytest
from playwright.sync_api import expect

import test_e09_captures_aide as aide
from volet_droit import toggle_panel

CSS = Path(__file__).resolve().parents[2] / "app" / "static" / "app.css"
CLICK = "Cliquez sur un paragraphe, un titre ou un élément de liste."
ERROR = "L'opération « Remplacer » a échoué."
LEVELS = {"info": "accent", "success": "ok", "warning": "warn", "error": "danger"}


def _open(page, ui):
    ui.open_bytes(page, "dossier.pdf", aide.atelier_pdf())
    ui.wait_open(page, "dossier.pdf", 6)


def _notify(page, level, text):
    page.evaluate("([l, t]) => Editor.notify(l, t)", [level, text])


def _lines(page):
    return page.locator("#messages .message")


def _rect(page, selector):
    return page.evaluate("(s) => { const r = document.querySelector(s).getBoundingClientRect();"
                         " return {top: r.top, bottom: r.bottom, left: r.left, right: r.right,"
                         " height: r.height, width: r.width}; }", selector)


def _box_place_gaps(page, where):
    """The box under the content of the panel, inside the panel and the window, over nothing."""
    gaps = []
    box = _rect(page, "#msgbox")
    side = _rect(page, "#side")
    view = page.evaluate("""() => {
      const v = Array.from(document.querySelectorAll('#side > .pview')).find((e) => !e.hidden);
      const r = v.getBoundingClientRect(); return {top: r.top, bottom: r.bottom, id: v.id};
    }""")
    stage = _rect(page, "#stage")
    if not (box["height"] > 0 and box["top"] >= view["bottom"] - 0.5):
        gaps.append(f"{where}: box {box} not under the view {view}")
    if not (box["bottom"] <= min(side["bottom"], page.evaluate("innerHeight")) + 0.5):
        gaps.append(f"{where}: box {box} past the bottom of the panel {side}")
    if box["left"] < stage["right"] - 0.5:
        gaps.append(f"{where}: box {box} over the page {stage}")
    # the content of the view scrolls above the box: nothing of the view under it
    covered = page.evaluate("""() => {
      const box = document.getElementById('msgbox').getBoundingClientRect();
      const v = Array.from(document.querySelectorAll('#side > .pview')).find((e) => !e.hidden);
      return Array.from(v.querySelectorAll('button, input, select, textarea, .cmd'))
        .filter((e) => e.getClientRects().length)
        .filter((e) => { const r = e.getBoundingClientRect(), p = e.closest('.pb, .pview').getBoundingClientRect();
                         const top = Math.max(r.top, p.top), bottom = Math.min(r.bottom, p.bottom);
                         return bottom > top && bottom > box.top + 0.5; })
        .map((e) => e.getAttribute('aria-label') || e.textContent.trim().slice(0, 30));
    }""")
    if covered:
        gaps.append(f"{where}: controls of the view under the box: {covered}")
    return gaps


def test_the_box_is_the_status_messages_at_the_bottom_of_every_task_and_view(page, ui):
    _open(page, ui)
    status = page.get_by_role("status", name="Messages")
    expect(status).to_have_count(1)
    expect(status).to_have_attribute("id", "messages")
    assert page.evaluate("!!document.querySelector('#side #messages')")
    gaps = []
    for task in ("Pages", "Ajouter", "Corriger", "Formulaire", "Structure", "Convertir"):
        ui.open_task(page, task)
        expect(page.locator("#msgbox")).to_be_visible()
        gaps += _box_place_gaps(page, task)
    # a view of a tool: the formatting of « Modifier le paragraphe » on page 1
    page.locator('.thumb[data-page="0"] .sheet').click()
    ui.command(page, "Modifier le paragraphe").click()
    page.wait_for_function("document.getElementById('page-image').complete")
    box = page.locator("#page-image").bounding_box()
    page.mouse.click(box["x"] + box["width"] * 200 / 595, box["y"] + box["height"] * 150 / 842)
    page.wait_for_selector("#panel-slot[role=toolbar]")
    expect(page.locator("#msgbox")).to_be_visible()
    gaps += _box_place_gaps(page, "vue Mise en forme")
    _notify(page, "info", "Une ligne de la vue")
    expect(page.get_by_role("status", name="Messages")).to_contain_text("Une ligne de la vue")
    assert not gaps, "\n".join(gaps)


def _visible_lines(page):
    """Lines of the box entirely seen in its scrolling area."""
    return page.evaluate("""() => {
      const area = document.querySelector('#msgbox .msgs').getBoundingClientRect();
      return Array.from(document.querySelectorAll('#messages .message')).filter((m) => {
        const r = m.getBoundingClientRect(); return r.top >= area.top - 0.5 && r.bottom <= area.bottom + 0.5;
      }).length;
    }""")


def test_fixed_height_three_to_four_lines_and_a_scroll_beyond(page, ui):
    expect(_lines(page)).to_have_count(0)
    expect(page.locator("#msgbox .msg-empty")).to_be_visible()
    expect(page.locator("#msgbox .msg-empty")).to_have_text("Aucun message.")
    empty = _rect(page, "#msgbox")["height"]
    _notify(page, "info", "Premier message")
    expect(page.locator("#msgbox .msg-empty")).to_be_hidden()
    one = _rect(page, "#msgbox")["height"]
    for i in range(29):
        _notify(page, "info", f"Message court {i}")
    expect(_lines(page)).to_have_count(30)
    thirty = _rect(page, "#msgbox")["height"]
    assert empty == one == thirty, (empty, one, thirty)
    seen = _visible_lines(page)
    assert 3 <= seen <= 4, f"{seen} short lines seen"
    area = page.locator("#msgbox .msgs")
    assert area.evaluate("e => e.scrollHeight > e.clientHeight + 20")
    # the scroll is inside the box: the oldest line is reached by the wheel on the box
    oldest = _lines(page).first
    expect(oldest).not_to_be_in_viewport(ratio=1)
    area.hover()
    for _ in range(20):
        page.mouse.wheel(0, 200)
    page.wait_for_timeout(200)
    assert area.evaluate("e => e.scrollTop > 0")
    assert _rect(page, "#msgbox")["height"] == empty


def test_a_line_has_its_level_icon_text_and_time_the_most_recent_at_the_top(page, ui):
    _open(page, ui)
    before = time.strftime("%H:%M")
    for level in LEVELS:
        _notify(page, level, f"Message de niveau {level}")
    after = time.strftime("%H:%M")
    gaps = []
    for level, var in LEVELS.items():
        line = page.locator(f"#messages .message.{level}", has_text=f"Message de niveau {level}")
        expect(line).to_have_count(1)
        expect(line).to_have_text(f"Message de niveau {level}")  # time and count out of the text
        got = line.evaluate("""(e, v) => {
          const probe = document.createElement('span'); probe.style.color = 'var(--' + v + ')';
          document.body.appendChild(probe); const want = getComputedStyle(probe).color; probe.remove();
          const meta = e.querySelector('.msg-meta');
          return {icon: getComputedStyle(e.querySelector('svg.ic')).color, want,
                  href: e.querySelector('svg.ic use').getAttribute('href'),
                  time: getComputedStyle(meta, '::after').content};
        }""", var)
        if got["icon"] != got["want"]:
            gaps.append(f"{level}: icon {got['icon']}, variable --{var} {got['want']}")
        if not re.fullmatch(r'"\d\d:\d\d"', got["time"]) or got["time"].strip('"') not in (before, after):
            gaps.append(f"{level}: time shown {got['time']}, clock {before} to {after}")
    assert not gaps, gaps
    # the most recent: last in the document, first on screen
    expect(_lines(page).last).to_have_text("Message de niveau error")
    tops = _lines(page).evaluate_all("els => els.map((e) => e.getBoundingClientRect().top)")
    assert tops == sorted(tops, reverse=True), tops


def test_five_identical_calls_make_one_line_counting_five(page, ui):
    _open(page, ui)
    for _ in range(5):
        _notify(page, "info", CLICK)
    lines = page.locator("#messages .message.info", has_text=CLICK)
    expect(lines).to_have_count(1)
    expect(lines).to_have_text(CLICK)
    expect(lines).to_have_attribute("data-count", "5")
    shown = lines.evaluate("e => getComputedStyle(e.querySelector('.msg-meta'), '::before').content")
    assert shown == '"×5"', shown
    expect(lines).to_have_accessible_name(re.compile(r"×5"))
    expect(lines).to_have_accessible_name(re.compile(re.escape(CLICK)))
    # another message between: the repetition comes back at the top, a new element
    lines.evaluate("e => e.dataset.seen = '1'")
    _notify(page, "error", ERROR)
    _notify(page, "info", CLICK)
    expect(lines).to_have_count(1)
    expect(page.locator("#messages .message.info:not([data-seen])", has_text=CLICK)).to_have_count(1)
    expect(_lines(page).last).to_have_text(CLICK)
    expect(_lines(page).last).to_have_attribute("data-count", "6")
    # same text, other level: a line of its own
    _notify(page, "warning", CLICK)
    expect(page.locator("#messages .message", has_text=CLICK)).to_have_count(2)


def test_no_line_leaves_by_itself_and_fifty_are_kept(page, ui):
    _open(page, ui)
    _notify(page, "error", ERROR)
    page.wait_for_timeout(9000)  # past the life of the bubble
    expect(page.locator("#messages .message.error")).to_have_text(ERROR)
    for i in range(60):
        _notify(page, "info", f"Message numéro {i}")
    expect(_lines(page)).to_have_count(50)
    expect(_lines(page).last).to_have_text("Message numéro 59")
    expect(_lines(page).first).to_have_text("Message numéro 10")
    expect(page.locator("#messages .message.error")).to_have_count(0)


def test_one_bubble_while_the_panel_is_closed_or_the_box_out_of_view(page, ui):
    _open(page, ui)
    bubbles = page.locator(".toast")
    page.wait_for_timeout(300)
    expect(bubbles).to_have_count(0)  # panel open, box seen: the opening message has no bubble
    _notify(page, "success", "Avec le panneau ouvert")
    page.wait_for_timeout(200)
    expect(bubbles).to_have_count(0)
    toggle_panel(page)
    expect(page.locator("#side")).to_be_hidden()
    _notify(page, "error", ERROR)
    expect(bubbles).to_have_count(1)
    expect(bubbles).to_have_text(ERROR)
    assert bubbles.evaluate("e => !e.classList.contains('message') && !e.querySelector('.message')")
    page_box, bubble = _rect(page, "#stage"), bubbles.bounding_box()
    assert bubble["x"] + bubble["width"] > page_box["left"] + page_box["width"] * 0.6  # bottom right
    assert bubble["y"] > page_box["top"] + page_box["height"] * 0.6
    _notify(page, "info", "Un message neuf")
    expect(bubbles).to_have_count(1)
    expect(bubbles).to_have_text("Un message neuf")
    shown = time.monotonic()
    expect(bubbles).to_have_count(0, timeout=10000)
    life = time.monotonic() - shown
    assert 3.5 <= life <= 8.5, f"bubble gone after {life:.1f} s"
    # the lines were written in the box, shown when the panel opens again
    toggle_panel(page)
    expect(page.locator("#msgbox")).to_be_visible()
    expect(page.locator("#messages .message.error")).to_have_text(ERROR)
    expect(_lines(page).last).to_have_text("Un message neuf")
    # reopened while a bubble is shown: the bubble leaves, the box shows it
    toggle_panel(page)
    _notify(page, "info", "Encore un")
    expect(bubbles).to_have_count(1)
    toggle_panel(page)
    expect(bubbles).to_have_count(0)
    # a window too low for the box: the bubble again
    page.set_viewport_size({"width": 1440, "height": 170})
    page.wait_for_timeout(200)
    assert page.evaluate("""() => { const r = document.getElementById('msgbox').getBoundingClientRect();
      return r.bottom > Math.min(innerHeight, document.getElementById('side').getBoundingClientRect().bottom) + 1; }""")
    _notify(page, "warning", "Fenêtre basse")
    expect(bubbles).to_have_count(1)
    expect(bubbles).to_have_text("Fenêtre basse")


def _css_block():
    text = CSS.read_text(encoding="utf-8")
    start = text.index("/* ---- the messages of Editor.notify (step 11)")
    end = text.index("@media", start)
    return text[start:end]


def _luminance(rgb):
    def chan(c):
        c = c / 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (chan(c) for c in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _contrast(a, b):
    la, lb = sorted((_luminance(a), _luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def _rgb(css):
    return tuple(int(float(v)) for v in re.findall(r"[0-9.]+", css)[:3])


READ_COLOURS = """() => {
  const box = getComputedStyle(document.getElementById('msgbox')).backgroundColor;
  const probe = document.createElement('span'); probe.style.color = 'var(--chrome-2)';
  document.body.appendChild(probe); const chrome2 = getComputedStyle(probe).color; probe.remove();
  return {box, chrome2, lines: Array.from(document.querySelectorAll('#messages .message')).map((m) => ({
    text: getComputedStyle(m.querySelector(':scope > span:not(.msg-meta)')).color,
    meta: getComputedStyle(m.querySelector('.msg-meta')).color}))};
}"""


def test_atelier_colours_in_both_themes_and_the_theme_followed(page, ui):
    block = _css_block()
    assert not re.search(r"#[0-9a-fA-F]{3,8}\b|rgba?\(", block), "a colour written in the rules of the box"
    _open(page, ui)
    for level in LEVELS:
        _notify(page, level, f"Contraste {level}")
    _notify(page, "info", "Répété")
    _notify(page, "info", "Répété")
    gaps, seen = [], {}
    for _ in range(2):
        theme = page.evaluate("document.documentElement.dataset.theme")
        got = page.evaluate(READ_COLOURS)
        seen[theme] = got["box"]
        if got["box"] != got["chrome2"]:
            gaps.append(f"{theme}: box {got['box']} is not --chrome-2 {got['chrome2']}")
        for line in got["lines"]:
            for part in ("text", "meta"):
                ratio = _contrast(_rgb(line[part]), _rgb(got["box"]))
                if ratio < 4.5:
                    gaps.append(f"{theme}: {part} {line[part]} on {got['box']}: {ratio:.2f}:1")
        page.locator("#btn-theme").click()
        page.wait_for_function("(t) => document.documentElement.dataset.theme !== t", arg=theme)
    assert set(seen) == {"clair", "sombre"}, seen
    assert seen["clair"] != seen["sombre"], "the box did not follow the theme"
    assert page.evaluate("performance.getEntriesByType('navigation').length") == 1  # no reload
    assert not gaps, "\n".join(gaps)


# ---- point 7: captures of the real window -------------------------------------------------

def _captures_dir(tmp_path) -> Path:
    target = Path(os.environ.get("EDITEUR_PDF_CAPTURES") or tmp_path / "captures")
    target.mkdir(parents=True, exist_ok=True)
    return target


@pytest.mark.skipif(os.environ.get("EDITOR_TEST_REAL_WINDOW") != "1",
                    reason="set EDITOR_TEST_REAL_WINDOW=1 to drive the real window")
def test_captures_of_the_real_window(browser, tmp_path):
    from fixtures.e08_fenetre import real_window
    from test_e09_fenetre_reelle import _set_size

    captures = _captures_dir(tmp_path)
    pdf = tmp_path / "dossier-inscription-2026.pdf"
    pdf.write_bytes(aide.atelier_pdf())
    written = []
    with real_window(pdf, tmp_path, browser.browser_type, ready_pages=6) as page:
        cdp_browser = page.context.browser
        for _ in range(5):
            _notify(page, "info", CLICK)
        _notify(page, "error", ERROR)
        expect(page.locator("#messages .message.info", has_text=CLICK)).to_have_attribute("data-count", "5")
        for width, height in ((1440, 900), (1024, 720)):
            _set_size(page, cdp_browser, (width, height), captures)
            for theme in ("clair", "sombre"):
                if page.evaluate("document.documentElement.dataset.theme") != theme:
                    page.locator("#btn-theme").click()
                    page.wait_for_function("(t) => document.documentElement.dataset.theme === t", arg=theme)
                page.mouse.move(2, 400)
                page.wait_for_timeout(400)
                assert not _box_place_gaps(page, f"{theme} {width}")
                target = captures / f"messages-{theme}-{width}.png"
                page.screenshot(path=str(target))
                written.append(target)
        toggle_panel(page)
        expect(page.locator("#side")).to_be_hidden()
        _notify(page, "success", "Document enregistré\u00a0: dossier-inscription-2026.pdf")
        expect(page.locator(".toast")).to_have_count(1)
        target = captures / "messages-bulle-panneau-ferme.png"
        page.screenshot(path=str(target))
        written.append(target)
        toggle_panel(page)
    assert all(p.stat().st_size > 10000 for p in written), written
